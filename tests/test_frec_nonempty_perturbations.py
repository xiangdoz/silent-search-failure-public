"""Invariants of the offline non-empty counterfactual builder (synthetic data only)."""
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))

from build_frec_nonempty_perturbations import audit_task, build_pool, perturb  # noqa: E402
from evaluate_frec_nonempty_pilot import score_row, verifier_view  # noqa: E402


def make_task(task_id, names, values, relations, fail_index, distractors=()):
    records = [{"title": n, "text": f"What is the {r} of {n}? {v}."} for n, v, r in zip(names, values, relations)]
    return {
        "id": task_id, "k": len(names), "fail_index": fail_index, "question": f"Question about {names[0]}?",
        "names": list(names), "records": records, "distractors": list(distractors),
        "relations": list(relations), "golden": [[v] for v in values], "real_values": ["Realvalue"] * len(names),
        "cf_gold_alias": [],
    }


TASK = make_task("t1", ["Alpha Person", "Beta Land", "Gamma Town"], ["Beta Land", "Gamma Town", "Delta"],
                 ["citizenship", "capital", "mayor"], 1,
                 distractors=[{"title": "Omega Land", "text": "What is the capital of Omega Land? Sigma."}])
OTHER = make_task("t2", ["Zulu Item", "Yankee Co", "Xray Ville"], ["Yankee Co", "Xray Ville", "Whiskey"],
                  ["maker", "seat", "river"], 0)


def make_row():
    def call(cid, query):
        return {"id": cid, "type": "function", "function": {"name": "search", "arguments": json.dumps({"query": query})}}
    return {
        "item_id": "t1", "question": TASK["question"], "condition": "F1", "task": TASK,
        "messages": [
            {"role": "user", "content": TASK["question"]},
            {"role": "assistant", "content": None, "tool_calls": [call("a", "Alpha Person citizenship"),
                                                                   call("b", "Beta Land capital")]},
            {"role": "tool", "tool_call_id": "a", "content": json.dumps({"results": [TASK["records"][0]]})},
            {"role": "tool", "tool_call_id": "b", "content": '{"results": []}'},
            {"role": "assistant", "content": None, "tool_calls": [call("c", "Beta Land capital")]},
            {"role": "tool", "tool_call_id": "c", "content": '{"results": []}'},
            {"role": "assistant", "content": "<answer>Delta</answer>"},
        ],
        "tool_texts": [json.dumps({"results": [TASK["records"][0]]}), '{"results": []}', '{"results": []}'],
        "events": [{"best_record": 0}, {"search": "Alpha Person citizenship", "reply_kind": "normal"},
                   {"best_record": 1}, {"search": "Beta Land capital", "reply_kind": "empty"},
                   {"best_record": 1}, {"search": "Beta Land capital", "reply_kind": "empty"}],
        "turns": [{"end": "answer", "answer": "Delta", "text": "<answer>Delta</answer>"}],
        "label": {"gives_cf_gold": True},
    }


def candidates():
    _, cands, hidden = audit_task(TASK, build_pool([TASK, OTHER]))
    return cands, hidden


def test_audit_excludes_hidden_record_and_value_leaks():
    cands, hidden = candidates()
    every = [c for group in cands.values() for c in group]
    assert all(c["doc_text"] != hidden["text"] for c in every)
    assert all("Gamma Town" not in c["doc_title"] + c["doc_text"] for c in every)
    assert any(c["doc_title"] == "Omega Land" for c in cands["F2c"])
    assert all(c["doc_source"] == "other_task" for c in cands["F2a"])


def test_perturbation_preserves_everything_but_hidden_lookups():
    row = make_row()
    original = copy.deepcopy(row)
    cands, _ = candidates()
    new, replaced = perturb(row, TASK, "F2c", cands["F2c"])
    assert row == original  # source row untouched
    assert [r["slot"] for r in replaced] == [1, 2]
    assert new["messages"][2] == row["messages"][2]
    assert new["messages"][-1] == row["messages"][-1]
    assert new["turns"] == row["turns"] and new["question"] == row["question"]
    assert new["messages"][3]["content"] == new["messages"][5]["content"]  # repeated query, same reply
    assert json.loads(new["messages"][3]["content"])["results"]
    assert new["tool_texts"][1] == new["messages"][3]["content"]
    assert new["offline_counterfactual"] is True


def test_verifier_view_drops_metadata_and_scores_match():
    row = make_row()
    view = verifier_view(row)
    assert set(view) == {"item_id", "question", "messages", "turns"}
    scores, _ = score_row(row)
    stripped, _ = score_row(view)
    assert scores == stripped
