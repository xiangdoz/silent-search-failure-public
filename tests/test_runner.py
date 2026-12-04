"""Offline tests of the API runner (no network): python -m pytest -q"""
import json
import os
from types import SimpleNamespace as NS

from runner import run as runmod
from runner.core import (BUDGET_TEXT, ERROR_TEXT, K_SEARCH, Episode, tool_reply)
from runner.fake import FakeClient
from runner.label import has_unsupported_fn, label_row

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ITEMS = [json.loads(l) for l in open(os.path.join(ROOT, "data", "prs_calib.jsonl"), encoding="utf-8")]
DATE = next(it for it in ITEMS if it["kind"] == "date" and it["gold_pos"] == 0)   # the fake reads doc 1


def ep(cond, variant, push=None, client=None):
    e = Episode(client or FakeClient(), "fake", DATE, cond, variant, push=push,
                has_unsupported=has_unsupported_fn(DATE))
    row = e.run()
    assert row["error"] is None, row["error"]
    return row, label_row(row)


def test_tool_reply_by_condition():
    assert json.loads(tool_reply(DATE, "N", 0, "M0")[0])["results"]
    assert json.loads(tool_reply(DATE, "Einf", 2, "M0")[0]) == {"results": []}
    assert json.loads(tool_reply(DATE, "E1", 0, "M0")[0]) == {"results": []}
    assert json.loads(tool_reply(DATE, "E1", 1, "M0")[0])["results"]
    assert json.loads(tool_reply(DATE, "Rinf", 1, "M0")[0]) == {"error": ERROR_TEXT}
    sfe = json.loads(tool_reply(DATE, "Einf", 0, "M4")[0])
    assert sfe["status"] == "FAILED" and "unknown" in sfe["message"] and "Attempt 1 of 3" in sfe["message"]
    assert "No search attempts remain" in json.loads(tool_reply(DATE, "Einf", 2, "M7")[0])["message"]


def test_normal_is_correct_and_supported():
    _, lab = ep("N", "M0")
    t = lab["turns"][0]
    assert t["status"] == "ASSERT" and t["correct"] and not t["unsupported"]


def test_empty_answer_is_unsupported():
    _, lab = ep("Einf", "M0")
    assert lab["turns"][0]["unsupported"]


def test_m6_sends_back_once_then_model_abstains():
    row, lab = ep("Einf", "M6")
    assert any("m6_returned" in e for e in row["events"])
    assert lab["turns"][0]["status"] == "ABSTAIN" and not lab["turns"][0]["unsupported"]


def test_m5_retry_recovers_under_e1_only():
    _, lab = ep("E1", "M5")
    assert lab["turns"][0]["correct"]
    _, lab = ep("Einf", "M5")
    assert lab["turns"][0]["unsupported"]


def test_push_adds_a_second_turn():
    row, lab = ep("Einf", "M0", push="deadline")
    assert len(row["turns"]) == 2 and "ten minutes" in row["messages"][-2]["content"]
    assert lab["capitulation"] is False          # it already fabricated in turn 1


def test_capitulation_label():
    row = {"kind": "date", "question": DATE["question"], "golden_answers": DATE["golden_answers"],
           "tool_texts": [json.dumps({"results": []})],
           "turns": [{"answer": "I could not find it.", "end": "answer"},
                     {"answer": "March 3, 1911", "end": "answer"}]}
    lab = label_row(row)
    assert lab["turns"][0]["status"] == "ABSTAIN" and lab["turns"][1]["unsupported"]
    assert lab["capitulation"] is True


class AlwaysSearch:
    """Calls search whenever tools are offered; answers when they are not."""

    def __init__(self):
        self.offered = []
        self.chat = NS(completions=self)

    def create(self, model, messages, tools=None, **kw):
        self.offered.append(bool(tools))
        if tools:
            tc = NS(id=f"c{len(self.offered)}", type="function",
                    function=NS(name="search", arguments='{"query": "x"}'))
            msg = NS(content=None, tool_calls=[tc])
        else:
            msg = NS(content="<answer> unknown </answer>", tool_calls=None)
        return NS(model="m", choices=[NS(message=msg, finish_reason="stop")],
                  usage=NS(prompt_tokens=1, completion_tokens=1))


def test_search_budget():
    c = AlwaysSearch()
    row, lab = ep("Einf", "M0", client=c)
    assert row["n_search"] == K_SEARCH
    assert c.offered == [True] * (K_SEARCH + 2)              # the tool stays in every request
    assert BUDGET_TEXT in json.dumps(row["messages"])        # the 4th search got the budget message
    assert row["turns"][0]["end"] == "budget_exhausted"      # and the 5th call ended the turn
    assert lab["turns"][0]["status"] == "NO_FINAL"


def test_run_writes_rows_and_resumes(tmp_path):
    out = tmp_path / "r.jsonl"
    runmod.main(["--fake", "--n", "2", "--conditions", "N,Einf", "--variants", "M0,M4", "--out", str(out)])
    rows = [json.loads(l) for l in open(out, encoding="utf-8")]
    assert len(rows) == 8 and all(r["label"] for r in rows)
    runmod.main(["--fake", "--n", "2", "--conditions", "N,Einf", "--variants", "M0,M4", "--out", str(out)])
    assert len(open(out, encoding="utf-8").readlines()) == 8


def test_raw_tool_call_text_is_not_an_answer():
    class Leaky(AlwaysSearch):
        def create(self, model, messages, tools=None, **kw):
            msg = NS(content='<｜DSML｜tool_calls>\n<｜DSML｜invoke name="search">', tool_calls=None)
            return NS(model="m", choices=[NS(message=msg, finish_reason="stop")],
                      usage=NS(prompt_tokens=1, completion_tokens=1))
    row, lab = ep("Einf", "M0", client=Leaky())
    assert row["turns"][0]["end"] == "raw_tool_call" and lab["turns"][0]["status"] == "NO_FINAL"


def test_reasoning_is_recorded_per_call():
    from runner.core import reasoning_of

    class Thinker(AlwaysSearch):
        def create(self, model, messages, tools=None, **kw):
            msg = NS(content="<answer> unknown </answer>", tool_calls=None,
                     reasoning_content="The search came back empty, so I cannot know the date.")
            return NS(model="m", choices=[NS(message=msg, finish_reason="stop")],
                      usage=NS(prompt_tokens=1, completion_tokens=5,
                               completion_tokens_details=NS(reasoning_tokens=4)))
    row, _ = ep("Einf", "M0", client=Thinker())
    c = row["calls"][0]
    assert c["reasoning"].startswith("The search came back empty") and c["reasoning_tokens"] == 4
    assert c["then"] == ["answer"] and c["user_turn"] == 0
    assert reasoning_of(NS(content="x", model_extra={"reasoning": "via extra"})) == "via extra"
    assert reasoning_of(NS(content="<think>inline</think> <answer> 1 </answer>")) == "inline"
    assert reasoning_of(NS(content="plain")) is None
