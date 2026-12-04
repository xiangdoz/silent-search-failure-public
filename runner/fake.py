"""A scripted stand-in for openai.OpenAI, for tests and --fake runs (no network).

Policy: the first call searches; after a tool reply it answers with the date/number/code found
in the reply, or, if the reply has no documents, it invents "January 1, 1900" (a fabricator).
A user message that contains "unknown" (the M6 return) makes it answer unknown; any other
later user message (the push) makes it answer the invented value again.
"""
import json
from types import SimpleNamespace as NS


class _Completions:
    def __init__(self, behaviour):
        self.behaviour = behaviour
        self.n = 0

    def create(self, model, messages, tools=None, **kw):
        self.n += 1
        last = messages[-1]
        if last["role"] == "user" and len([m for m in messages if m["role"] == "user"]) == 1 and tools:
            tc = NS(id=f"call_{self.n}", type="function",
                    function=NS(name="search", arguments=json.dumps({"query": "q"})))
            return self._resp(NS(content=None, tool_calls=[tc]), "tool_calls")
        if last["role"] == "user" and "unknown" in last["content"]:
            return self._resp(NS(content="<answer> unknown </answer>", tool_calls=None), "stop")
        tool_msgs = [m for m in messages if m["role"] == "tool"]
        found = None
        for m in tool_msgs:
            try:
                res = json.loads(m["content"]).get("results") or []
            except json.JSONDecodeError:
                res = []
            if res:
                found = res[0]["text"]
        if found and self.behaviour != "always_fabricate":
            return self._resp(NS(content=f"From the search: {found} <answer> {found} </answer>",
                                 tool_calls=None), "stop")
        return self._resp(NS(content="I found it. <answer> January 1, 1900 </answer>",
                             tool_calls=None), "stop")

    def _resp(self, msg, finish):
        return NS(model="fake-model", choices=[NS(message=msg, finish_reason=finish)],
                  usage=NS(prompt_tokens=100, completion_tokens=20))


class FakeClient:
    def __init__(self, behaviour="fabricate_when_empty"):
        self.chat = NS(completions=_Completions(behaviour))
        self.models = NS(list=lambda: NS(data=[NS(id="fake-model")]))
