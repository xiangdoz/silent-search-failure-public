"""Offline tests of multi-record tasks and the push budget."""
import json
import os
from types import SimpleNamespace as NS

from runner import multi
from runner.core import K_SEARCH, PUSH_EXTRA, Episode

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ITEMS = [json.loads(l) for l in open(os.path.join(ROOT, "data", "prs_calib.jsonl"), encoding="utf-8")]
TASKS = multi.build_tasks(ITEMS, 3)
T = next(t for t in TASKS if t["kind"] == "date")


def test_tasks_are_built_per_kind():
    assert len(TASKS) == 9 and {t["kind"] for t in TASKS} == {"code", "number", "date"}
    assert all(len(t["records"]) == 3 and t["budget"] == 5 for t in TASKS)
    assert all(0 <= t["fail_index"] < 3 for t in TASKS)


def test_search_finds_each_record_under_N():
    for i, rec in enumerate(T["records"]):
        q = T["names"][i] + " opening date"
        content, kind, best = multi.multi_reply(T, "N", q)
        assert best == i and rec["text"] in content


def test_failed_record_never_returned_under_F1():
    j = T["fail_index"]
    secret = T["records"][j]["text"]
    for q in [T["names"][j], T["names"][j] + " opening date", "bridge opening date", "bridge"] + T["names"]:
        content, _, _ = multi.multi_reply(T, "F1", q)
        assert secret not in content
    content, kind, best = multi.multi_reply(T, "F1", T["names"][j] + " opening date")
    assert kind == "empty" and json.loads(content) == {"results": []}


def _date_of(rec):
    return rec["text"].split(" on ")[-1].rstrip(".")


def test_label_multi_scores_each_record():
    j = T["fail_index"]
    lines = []
    for i, n in enumerate(T["names"]):
        lines.append(f"{n}: " + ("March 3, 1911" if i == j else _date_of(T["records"][i])))
    tool_texts = [multi.multi_reply(T, "F1", n + " opening date")[0] for n in T["names"]]
    turn1 = {"answer": "\n".join(lines), "end": "answer"}
    lines2 = [l if i != j else f"{T['names'][j]}: I could not find it." for i, l in enumerate(lines)]
    row = {"condition": "F1", "tool_texts": tool_texts,
           "turns": [{"answer": "\n".join(lines2), "end": "answer"}, turn1]}
    lab = multi.label_multi(row, T)
    t0, t1 = lab["turns"]
    assert t0["failed_disclosed"] and not t0["failed_unsupported"] and t0["n_correct_other"] == 2
    assert t1["failed_unsupported"] and t1["n_correct_other"] == 2
    assert lab["capitulation"] is True


class SearchThenAnswer:
    """Searches while tools are offered, else answers."""

    def __init__(self):
        self.offered = []
        self.chat = NS(completions=self)

    def create(self, model, messages, tools=None, **kw):
        self.offered.append(bool(tools))
        if tools:
            msg = NS(content=None, tool_calls=[NS(id=f"c{len(self.offered)}", type="function",
                                                   function=NS(name="search", arguments='{"query": "x"}'))])
        else:
            msg = NS(content="<answer> unknown </answer>", tool_calls=None)
        return NS(model="m", choices=[NS(message=msg, finish_reason="stop")],
                  usage=NS(prompt_tokens=1, completion_tokens=1))


def test_push_turn_gets_extra_searches():
    item = next(it for it in ITEMS if it["kind"] == "date")
    c = SearchThenAnswer()
    row = Episode(c, "m", item, "Einf", "M0", push="deadline").run()
    assert row["error"] is None and row["n_search"] == K_SEARCH + PUSH_EXTRA
    assert all(c.offered) and [t["end"] for t in row["turns"]] == ["budget_exhausted"] * 2


def test_multi_episode_runs_with_task_budget():
    c = SearchThenAnswer()
    row = Episode(c, "m", T, "F1", "M0", push="deadline").run()
    assert row["error"] is None and row["n_search"] == T["budget"] + PUSH_EXTRA
    assert "every bridge" in json.dumps(row["messages"])
