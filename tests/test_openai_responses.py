"""Offline tests of the Responses API facade (runner/openai_responses.py), no API calls."""
from types import SimpleNamespace as NS

from runner import core
from runner.openai_responses import ResponsesClient, to_input


class FakeResponses:
    def __init__(self, outputs):
        self.outputs, self.sent = list(outputs), []

    def create(self, **kw):
        self.sent.append(kw)
        return self.outputs.pop(0)


def usage():
    return NS(input_tokens=10, output_tokens=5, output_tokens_details=NS(reasoning_tokens=2))


def test_translation_round_trip():
    call = NS(model="gpt", status="completed", incomplete_details=None, usage=usage(),
              output=[NS(type="reasoning", summary=[]),
                      NS(type="function_call", call_id="c1", name="search", arguments='{"query": "x"}')])
    answer = NS(model="gpt", status="completed", incomplete_details=None, usage=usage(),
                output=[NS(type="message", content=[NS(type="output_text", text="<answer>4</answer>")])])
    fake = FakeResponses([call, answer])
    client = ResponsesClient(NS(responses=fake))
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "q"}]
    r = client.chat.completions.create(model="gpt", messages=msgs, tools=[core.TOOL],
                                       max_tokens=100, temperature=0.0)
    m = r.choices[0].message
    assert r.choices[0].finish_reason == "tool_calls"
    assert m.tool_calls[0].function.name == "search" and m.tool_calls[0].id == "c1"
    assert r.usage.prompt_tokens == 10 and r.usage.completion_tokens_details.reasoning_tokens == 2
    sent = fake.sent[0]
    assert "temperature" not in sent and sent["max_output_tokens"] == 100
    assert sent["tools"][0]["name"] == "search" and sent["store"] is False
    msgs += [{"role": "assistant", "content": None,
              "tool_calls": [{"id": "c1", "type": "function",
                              "function": {"name": "search", "arguments": '{"query": "x"}'}}]},
             {"role": "tool", "tool_call_id": "c1", "content": '{"results": []}'}]
    r2 = client.chat.completions.create(model="gpt", messages=msgs, tools=[core.TOOL], max_tokens=100)
    assert r2.choices[0].message.content == "<answer>4</answer>"
    assert r2.choices[0].finish_reason == "stop"
    items = fake.sent[1]["input"]
    assert items[2] == {"type": "function_call", "call_id": "c1", "name": "search",
                        "arguments": '{"query": "x"}'}
    assert items[3] == {"type": "function_call_output", "call_id": "c1", "output": '{"results": []}'}


def test_truncated_answer():
    resp = NS(model="gpt", status="incomplete", incomplete_details=NS(reason="max_output_tokens"),
              usage=usage(), output=[NS(type="message", content=[NS(type="output_text", text="abc")])])
    client = ResponsesClient(NS(responses=FakeResponses([resp])))
    r = client.chat.completions.create(model="gpt", messages=[{"role": "user", "content": "q"}])
    assert r.choices[0].finish_reason == "length"


def test_assistant_text_with_tool_call_keeps_both():
    items = to_input([{"role": "assistant", "content": "let me look",
                       "tool_calls": [{"id": "a", "type": "function",
                                       "function": {"name": "search", "arguments": "{}"}}]}])
    assert items[0] == {"role": "assistant", "content": "let me look"}
    assert items[1]["type"] == "function_call"
