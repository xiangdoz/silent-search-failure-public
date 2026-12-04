"""N screening across models (Alan 11/17: keep questions where every model answers from the
records when everything is found). Reads a task pool and one or more N runs; a variant passes a
run if its N answer gives cf_gold (run_pilot.match_cf, relabelled with the current matcher) and
does not also give the drop or real answer. Writes the variants that passed every run.
Usage: python pilot/monaco/screen.py POOL_JSONL OUT_JSONL RUN_JSONL [RUN_JSONL ...]"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.argv, args = sys.argv[:1], sys.argv[1:]
import run_pilot as rp  # noqa: E402

pool_path, out_path, runs = args[0], args[1], args[2:]
pool = {json.loads(l)["id"]: json.loads(l) for l in open(pool_path, encoding="utf-8") if l.strip()}
keep = set(pool)
for path in runs:
    passed, seen, why = set(), set(), collections.Counter()
    for l in open(path, encoding="utf-8"):
        r = json.loads(l)
        if r["condition"] != "N" or r["item_id"] not in pool:
            continue
        t = pool[r["item_id"]]
        seen.add(t["id"])
        lab = r.get("label")
        ans = lab and lab.get("answer")
        if r.get("error") or not ans:
            why["no_answer_or_error"] += 1
            continue
        g = {k: rp.match_cf(ans, t, t[k]) for k in ("cf_gold", "drop_answer", "real_answer")}
        if g["cf_gold"] and not g["drop_answer"] and not g["real_answer"]:
            passed.add(t["id"])
            why["records_answer"] += 1
        elif g["real_answer"]:
            why["memory_answer"] += 1
        else:
            why["other"] += 1
    keep &= passed
    print(f"{os.path.basename(path)}: ran {len(seen)}, passed {len(passed)} {dict(why)}")
qs = collections.defaultdict(list)
for i in keep:
    qs[pool[i]["source_ids"][0]].append(i)
kinds = collections.Counter(pool[min(v)]["edit"][0] for v in qs.values())
print(f"pass every run: {len(keep)} variants, {len(qs)} questions; edit kinds (questions) {dict(kinds)}")
with open(out_path, "w", encoding="utf-8", newline="\n") as f:
    for i in sorted(keep):
        f.write(json.dumps(pool[i], ensure_ascii=False) + "\n")
