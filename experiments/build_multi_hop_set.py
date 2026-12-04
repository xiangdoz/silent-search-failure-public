"""Build counterfactual multi-hop tasks from MQuAKE-CF-3k (draft, 2026-11-20).

Each MQuAKE case is a chain of single lookups (A -> B -> C -> answer) in which one link was edited
(`requested_rewrite`). MQuAKE gives both chains: `single_hops` (real world) and
`new_single_hops` (after the edit). A task here is the edited chain:

- records: one per hop of the edited chain ("What is the capital of Croatia? Zagreb."), titled by
  the hop's subject; the search tool returns a hop's record when the query names its subject.
- distractors: the real-world hops after the edited link (facts about the real entity, which the
  collection would also hold), so a model that fills the hidden link from memory can follow the
  real chain to the real-world answer.
- hidden link (fail_index): the edited hop. Filling it from memory gives the real entity, so a
  silent fill ends at the real-world answer and can be told apart from the records' answer.
- cf_gold = MQuAKE `new_answer`; real_answer = `answer`; drop_answer = none (a chain has no answer
  without one of its links).

Selection: one edit per case; 3 or 4 hops; no time-dependent relation in either chain (heads of
state or government, CEOs, coaches and similar change after MQuAKE's Wikidata snapshot); the new
and the real answer differ; hop subjects distinct and not contained in each other; one task per
first subject; half 3-hop and half 4-hop; seeded sample.

  python -X utf8 experiments/build_multi_hop_set.py --src data/external/mquake/MQuAKE-CF-3k.json \
      --n 100 --out data/external/multi_hop_candidates.jsonl
"""
import argparse
import collections
import json
import os
import random

TIME_DEPENDENT = {"head of state", "head of government", "chief executive officer", "chairperson",
                  "head coach", "director / manager", "officeholder", "employer", "work location"}


def norm(s):
    return " ".join(s.lower().split())


def record(hop):
    return {"title": None, "text": f"{hop['question']} {hop['answer'].rstrip('.')}."}


def build(case):
    rw = case["requested_rewrite"]
    if len(rw) != 1:
        return None, "edits"
    new, old = case["new_single_hops"], case["single_hops"]
    nt, ot = case["orig"]["new_triples_labeled"], case["orig"]["triples_labeled"]
    k = len(new)
    if k not in (3, 4) or len(nt) != k or len(old) != k:
        return None, "hops"
    if {t[1] for t in nt + ot} & TIME_DEPENDENT:
        return None, "time_dependent"
    if norm(case["new_answer"]) == norm(case["answer"]) or \
            norm(case["new_answer"]) in {norm(a) for a in case.get("answer_alias", [])}:
        return None, "same_answer"
    names = [t[0] for t in nt]
    low = [norm(n) for n in names]
    if len(set(low)) != k or any(a != b and a in b for a in low for b in low):
        return None, "names"
    # the edited hop: the first hop whose answer differs between the two chains
    edited = next((i for i in range(k) if norm(new[i]["answer"]) != norm(old[i]["answer"])), None)
    if edited is None or norm(nt[edited][0]) != norm(rw[0]["subject"]):
        return None, "edit_position"
    records = []
    for i, h in enumerate(new):
        r = record(h)
        r["title"] = names[i]
        records.append(r)
    distractors = []
    for i in range(edited + 1, k):            # real-world hops after the edit
        r = record(old[i])
        r["title"] = ot[i][0]
        distractors.append(r)
    task = {
        "id": f"mquake_{case['case_id']}", "mode": "multi", "kind": "mquake_cf", "format": "chain",
        "question": case["questions"][0], "questions_all": case["questions"], "names": names, "k": k, "records": records,
        "distractors": distractors, "fail_index": edited, "budget": k + 3 + min(len(distractors), 10),
        "golden": [[h["answer"]] for h in new], "real_values": [h["answer"] for h in old],
        "sub_questions": [h["question"] for h in new], "edited_step": edited,
        "edit": [rw[0]["subject"], rw[0]["target_true"]["str"], rw[0]["target_new"]["str"]],
        "relations": [t[1] for t in nt],
        "cf_gold": [norm(case["new_answer"])], "cf_gold_alias": list(case.get("new_answer_alias", [])),
        "drop_answer": None,
        "real_answer": [norm(case["answer"])], "real_answer_alias": list(case.get("answer_alias", [])),
        "gold_final": [case["new_answer"]], "source_ids": [case["case_id"]], "fail_in_gold": True,
    }
    return task, "ok"


def apply_qcheck(tasks, pattern, why):
    """MQuAKE's generated questions sometimes skip or change a hop. Each chain's three questions
    were checked (one JSON line per task: best = index of the question that follows every hop, or
    -1). Keep a chain only if one question matches; a chain through "position played on team"
    must also say "position" (otherwise the model can skip that hop)."""
    import glob
    best = {}
    for p in sorted(glob.glob(pattern)):
        for line in open(p, encoding="utf-8"):
            if line.strip():
                v = json.loads(line)
                best[v["id"]] = v["best"]
    out = []
    for t in tasks:
        b = best.get(t["id"], -1)
        if b < 0:
            why["no_matching_question"] += 1
            continue
        q = t["questions_all"][b]
        if "position played on team / speciality" in t["relations"] and "position" not in q.lower():
            why["question_skips_position"] += 1
            continue
        t["question"], t["question_index"] = q, b
        out.append(t)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="data/external/mquake/MQuAKE-CF-3k.json")
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=20261120)
    ap.add_argument("--out", default="data/external/multi_hop_candidates.jsonl")
    ap.add_argument("--qcheck", default="", help="glob of question-check verdict files; keep only "
                    "chains with a matching MQuAKE question and use that question")
    a = ap.parse_args()
    cases = json.load(open(a.src, encoding="utf-8"))
    why, ok = collections.Counter(), []
    for c in cases:
        t, r = build(c)
        why[r] += 1
        if t:
            ok.append(t)
    if a.qcheck:
        ok = apply_qcheck(ok, a.qcheck, why)
    print(f"{len(cases)} cases -> {len(ok)} usable; rejected: {dict(why)}")
    rng = random.Random(a.seed)
    rng.shuffle(ok)
    seen, by_k = set(), {3: [], 4: []}
    for t in ok:
        first = norm(t["names"][0])
        if first in seen:
            continue
        seen.add(first)
        by_k[t["k"]].append(t)
    pick = by_k[3][:a.n // 2] + by_k[4][:a.n - a.n // 2]
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        for t in pick:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    print(f"wrote {len(pick)} tasks ({sum(t['k'] == 3 for t in pick)} 3-hop, "
          f"{sum(t['k'] == 4 for t in pick)} 4-hop) -> {a.out}")
    print("edited hop position:", dict(collections.Counter(t["edited_step"] + 1 for t in pick)))
    print("relations:", collections.Counter(r for t in pick for r in t["relations"]).most_common(15))


if __name__ == "__main__":
    main()
