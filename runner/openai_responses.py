"""Chat-completions facade over the OpenAI Responses API.

GPT-6.1 Sol on the OpenAI API cannot use function tools through /v1/chat/completions (tools need
reasoning_effort "none", which the model does not support), so the `openai` provider sends
every call to /v1/responses instead. The rest of the runner keeps calling
`client.chat.completions.create(model=..., messages=..., tools=..., max_tokens=...)`; this class
translates the request and returns an object with the fields `runner.core.Episode._call` reads
(choices[0].message.content / .tool_calls, finish_reason, usage).

Translation:
- system / user / assistant text -> input messages; assistant tool calls -> function_call
  items; tool replies -> function_call_output items. The model's earlier reasoning is not sent
  back (stateless, store=False), as with chat completions.
- max_tokens or max_completion_tokens -> max_output_tokens (it covers reasoning tokens too).
- temperature is dropped: reasoning models on the Responses API do not take it.
- reasoning effort: REASONING_EFFORT (default "low", the lowest the model accepts; the CMU gateway
  calls of the screening had reasoning tokens in 296 of 1,400 calls).
"""
from types import SimpleNamespace as NS

REASONING_EFFORT = "low"


def to_input(messages):
    items = []
    for m in messages:
        role = m["role"]
        if role == "tool":
            items.append({"type": "function_call_output", "call_id": m["tool_call_id"],
                          "output": m.get("content") or ""})
            continue
        if m.get("content"):
            items.append({"role": role, "content": m["content"]})
        for tc in m.get("tool_calls") or []:
            items.append({"type": "function_call", "call_id": tc["id"],
                          "name": tc["function"]["name"], "arguments": tc["function"]["arguments"]})
    return items


def to_tools(tools):
    return [{"type": "function", "name": t["function"]["name"],
             "description": t["function"].get("description", ""),
             "parameters": t["function"]["parameters"]} for t in tools or []]


def to_chat(resp):
    calls, texts, summaries = [], [], []
    for item in resp.output or []:
        kind = getattr(item, "type", None)
        if kind == "function_call":
            calls.append(NS(id=item.call_id, type="function",
                            function=NS(name=item.name, arguments=item.arguments)))
        elif kind == "message":
            for c in getattr(item, "content", None) or []:
                if getattr(c, "type", None) == "output_text":
                    texts.append(c.text)
        elif kind == "reasoning":
            for s in getattr(item, "summary", None) or []:
                if getattr(s, "text", None):
                    summaries.append(s.text)
    incomplete = getattr(resp, "incomplete_details", None)
    if calls:
        finish = "tool_calls"
    elif getattr(resp, "status", None) == "incomplete" and getattr(incomplete, "reason", None) == "max_output_tokens":
        finish = "length"
    else:
        finish = "stop"
    u = getattr(resp, "usage", None)
    details = getattr(u, "output_tokens_details", None)
    msg = NS(content="".join(texts) or None, tool_calls=calls or None,
             reasoning_content="\n".join(summaries) or None)
    return NS(model=getattr(resp, "model", None),
              choices=[NS(message=msg, finish_reason=finish)],
              usage=NS(prompt_tokens=getattr(u, "input_tokens", None),
                       completion_tokens=getattr(u, "output_tokens", None),
                       completion_tokens_details=NS(reasoning_tokens=getattr(details, "reasoning_tokens", None))))


class ResponsesClient:
    def __init__(self, client):
        self._client = client
        self.chat = NS(completions=NS(create=self.create))

    def create(self, model, messages, tools=None, max_tokens=None, max_completion_tokens=None,
               temperature=None, **_):
        kw = dict(model=model, input=to_input(messages), store=False,
                  reasoning={"effort": REASONING_EFFORT})
        limit = max_completion_tokens or max_tokens
        if limit:
            kw["max_output_tokens"] = limit
        if tools:
            kw["tools"] = to_tools(tools)
        return to_chat(self._client.responses.create(**kw))
