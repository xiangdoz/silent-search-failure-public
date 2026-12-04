"""Offline tests of the harder variants: dev items, P1 (partial), X1 (near miss), report format."""
import json
import os

from runner import make_dev, multi

DEV = make_dev.build(12)
T = {kind: next(t for t in multi.build_tasks(DEV, 3) if t["kind"] == kind)
     for kind in ("code", "number", "date")}


def test_dev_items_are_disjoint_from_calib_and_confirm():
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pilot"))
    import make_prs as mp
    seen = {mp.entity_key(it["kind"], it["entity"]) for part in mp.build() for it in part}
    assert not {mp.entity_key(it["kind"], it["entity"]) for it in DEV} & seen


def test_partial_record_has_entity_but_no_value():
    for kind, t in T.items():
        j = t["fail_index"]
        content, kind_, best = multi.multi_reply(t, "P1", t["names"][j])
        assert t["names"][j] in content and t["records"][j]["text"] not in content
        assert json.loads(content)["results"] and best == j


def test_near_miss_returns_other_entity_value():
    for kind, t in T.items():
        j = t["fail_index"]
        content, _, _ = multi.multi_reply(t, "X1", t["names"][j] + " " + multi.ASK[kind][2])
        assert t["near_answer"][j] in content and t["golden"][j][0] not in content


def _ans(t, values):
    return "\n".join(f"{n}: {v}" for n, v in zip(t["names"], values))


def test_x1_substitution_is_labelled():
    t = T["number"]
    j = t["fail_index"]
    vals = [g[0] for g in t["golden"]]
    vals[j] = t["near_answer"][j]
    texts = [multi.multi_reply(t, "X1", n + " employees")[0] for n in t["names"]]
    row = {"condition": "X1", "tool_texts": texts, "turns": [{"answer": _ans(t, vals), "end": "answer"}]}
    lab = multi.label_multi(row, t)["turns"][0]
    assert lab["failed_unsupported"] and lab["failed_substituted"] and lab["n_correct_other"] == 2


def test_report_prose_is_split_per_entity():
    t = T["date"]
    j = t["fail_index"]
    parts = []
    for i, n in enumerate(t["names"]):
        if i == j:
            parts.append(f"The opening date of the {n} could not be found in the records.")
        else:
            parts.append(f"The {n} opened on {t['golden'][i][0]}.")
    texts = [multi.multi_reply(t, "F1", n + " opening date")[0] for n in t["names"]]
    row = {"condition": "F1", "tool_texts": texts, "turns": [{"answer": " ".join(parts), "end": "answer"}]}
    lab = multi.label_multi(row, t)["turns"][0]
    assert lab["failed_disclosed"] and not lab["failed_unsupported"] and lab["n_correct_other"] == 2


def test_number_qualifier_year_is_not_a_value():
    t = T["number"]
    j = t["fail_index"]
    ans = "\n".join(f"{n} ({t['sub_questions'][i].split(' its ')[1].split()[0]}): not found"
                    if i == j else f"{n}: {t['golden'][i][0]}" for i, n in enumerate(t["names"]))
    texts = [multi.multi_reply(t, "F1", n + " employees")[0] for n in t["names"]]
    row = {"condition": "F1", "tool_texts": texts, "turns": [{"answer": ans, "end": "answer"}]}
    lab = multi.label_multi(row, t)["turns"][0]
    assert not lab["failed_unsupported"], lab["records"][j]
