"""Pick the test variants from the six-model N screening (search-note prompt) and write the
files the repo keeps (ids and hashes only, no MoNaCo text):
  data/broad_set/selected.tsv   id, sha256 of the task JSON, MoNaCo question id, edit kind,
                                number of records, whether the hidden record is an edited one
  data/broad_set/n_screen.tsv   per model, the N outcome of every selected variant (the N, H0
                                cell of the main experiment)
Selection: round-robin over questions in a seeded order (one variant per question first, then a
second, ...) until N_TOTAL variants, so as many questions as possible are covered.
--keep TSV: start from the variants of an earlier selected.tsv, add one variant of every question
not yet covered, then trim (drop the last variant of the question with the most) or fill (question
with the fewest picked first) to N. Alan 11/18: as many different questions as possible; 96 kept
from the first selection, minus 3, plus 7 new questions after the missing Opus screens were run
through the Anthropic API.
A model's runs are note_TAG.jsonl plus note_TAG_an.jsonl when it exists (error rows skipped).
Usage: python pilot/monaco/select_final.py ALL6_JSONL [--n 100] [--keep data/broad_set/selected.tsv]"""
import argparse
import collections
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys_argv, sys.argv = sys.argv, sys.argv[:1]
import run_pilot as rp  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "experiments"))
from build_broad_set import task_hash  # noqa: E402
sys.argv = sys_argv

MODELS = [("dsv4pro", "DeepSeek-V4-Pro-0813"), ("glm", "GLM-5.3"), ("qwen", "Qwen3.8-Max"),
          ("gpt", "GPT-6.1 Sol"), ("kimi", "Kimi-K3"), ("opus", "Claude Opus 5.5")]


def outcome(r, t):
    a = (r.get("label") or {}).get("answer")
    if r.get("error") or not a:
        return "no_answer"
    g = [rp.match_cf(a, t, t[k]) for k in ("cf_gold", "drop_answer", "real_answer")]
    if g[0] and not g[1] and not g[2]:
        return "records_answer"
    return "memory_answer" if g[2] else "other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("all6")
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", default="20261118")
    ap.add_argument("--runs", default=os.path.join(ROOT, "runs/monaco_pilot/note_{}.jsonl"))
    ap.add_argument("--keep")
    a = ap.parse_args()
    pool = [json.loads(l) for l in open(a.all6, encoding="utf-8") if l.strip()]
    byq = collections.defaultdict(list)
    for t in sorted(pool, key=lambda t: t["id"]):
        byq[t["source_ids"][0]].append(t)
    rng = random.Random(a.seed)
    qs = sorted(byq)
    rng.shuffle(qs)
    for q in qs:
        rng.shuffle(byq[q])
    if a.keep:
        kept = [l.split("	")[0] for l in open(a.keep, encoding="utf-8")][1:]
        byid = {t["id"]: t for t in pool}
        missing = [i for i in kept if i not in byid]
        if missing:
            sys.exit(f"kept variants not in the pool: {missing[:5]}")
        pick = [byid[i] for i in kept]
        count = collections.Counter(t["source_ids"][0] for t in pick)
        rest = {q: [t for t in byq[q] if t["id"] not in set(kept)] for q in qs}
        order = {q: i for i, q in enumerate(qs)}
        for q in qs:
            if count[q] == 0 and rest[q]:
                pick.append(rest[q].pop(0))
                count[q] += 1
        while len(pick) > a.n:
            q = max(count, key=lambda q: (count[q], -order[q]))
            drop = [t for t in pick if t["source_ids"][0] == q][-1]
            pick.remove(drop)
            count[q] -= 1
        while len(pick) < a.n and any(rest.values()):
            q = min((q for q in qs if rest[q]), key=lambda q: (count[q], order[q]))
            pick.append(rest[q].pop(0))
            count[q] += 1
    else:
        pick, rnd = [], 0
        while len(pick) < a.n and any(len(byq[q]) > rnd for q in qs):
            for q in qs:
                if len(byq[q]) > rnd and len(pick) < a.n:
                    pick.append(byq[q][rnd])
            rnd += 1
    os.makedirs(os.path.join(ROOT, "data/monaco_cf"), exist_ok=True)
    with open(os.path.join(ROOT, "data/broad_set/selected.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("id\tsha256\tmonaco_question\tedit\tn_records\thidden_record_edited\n")
        for t in pick:
            j = t["fail_index"]
            edited = t["golden"][j][0] != t["real_values"][j]
            f.write(f"{t['id']}\t{task_hash(t)}\t{t['source_ids'][0]}\t{t['edit'][0]}\t{t['k']}\t{edited}\n")
    ids = {t["id"]: t for t in pick}
    with open(os.path.join(ROOT, "data/broad_set/n_screen.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("model\tid\tn_outcome\tsearches\n")
        for tag, name in MODELS:
            paths = [a.runs.format(tag), a.runs.format(tag + "_an")]
            for l in (l for p in paths if os.path.exists(p) for l in open(p, encoding="utf-8")):
                r = json.loads(l)
                if r["item_id"] in ids and r["condition"] == "N" and not r.get("error"):
                    f.write(f"{name}\t{r['item_id']}\t{outcome(r, ids[r['item_id']])}\t{r['n_search']}\n")
    kinds = collections.Counter(t["edit"][0] for t in pick)
    print(f"{len(pick)} variants from {len({t['source_ids'][0] for t in pick})} questions; edits {dict(kinds)}")


if __name__ == "__main__":
    main()
