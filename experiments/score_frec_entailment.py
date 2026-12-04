"""Score Multi-hop N and offline F2 trajectories with MiniCheck entailment (gate splits only).

OFFLINE COUNTERFACTUAL F2 TRAJECTORIES; see runs/frec_nonempty_failure/README.md.

Only the verifier view (item_id, question, messages, turns) is passed to the pair
builder. Held-out source groups are refused unless --allow-heldout is given (it is
not used for the gate). F1 rows are not scored: the policy is V1 AND entailment,
and V1 already rejects 99% of F1.

Pair probabilities are cached by sha256(premise | claim) in pair_cache.jsonl,
appended after every batch, so runs are resumable.

Run (venv with torch):
  .venv/Scripts/python -X utf8 experiments/score_frec_entailment.py --benchmark 80
  .venv/Scripts/python -X utf8 experiments/score_frec_entailment.py
"""

import argparse
import csv
import json
import os
import random
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from frec.entailment import aggregate, build_pairs, pair_key  # noqa: E402

DATA = Path(r"D:\11768\silent-search-failure-data")
F2_DIR = ROOT / "runs" / "frec_nonempty_failure"
OUT = ROOT / "runs" / "frec_entailment"
TAGS = ("dsv4pro", "glm53", "fw_qwen38", "fw_kimik3", "oa_gpt61", "an_opus55")
GATE_SETS = {"pilot_development", "development", "calibration"}
VIEW_KEYS = ("item_id", "question", "messages", "turns")


def read_jsonl(path):
    with open(path, encoding="utf8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def load_rows(allowed_sets):
    manifest = list(csv.DictReader(open(F2_DIR / "perturbation_manifest.csv", encoding="utf8")))
    split = {m["item_id"]: m["set"] for m in manifest}
    status = {(m["tag"], m["item_id"], m["condition"]): m["status"] for m in manifest}
    rows = []
    for tag in TAGS:
        sources = [("N", DATA / "runs" / "multi_hop_set" / tag / "N_brief_H0.jsonl")]
        sources += [(c, F2_DIR / "trajectories" / tag / f"{c}_offline_counterfactual.jsonl") for c in ("F2a", "F2b", "F2c")]
        for condition, path in sources:
            for row in read_jsonl(path):
                item = row["item_id"]
                if split[item] not in allowed_sets:
                    continue
                if condition != "N" and status[(tag, item, condition)] != "perturbed":
                    continue
                rows.append({"tag": tag, "item_id": item, "set": split[item], "condition": condition,
                             "view": {k: row.get(k) for k in VIEW_KEYS}})
    return rows


def load_cache(path):
    cache = {}
    if path.exists():
        for line in open(path, encoding="utf8"):
            if line.strip():
                entry = json.loads(line)
                cache[entry["key"]] = entry["p"]
    return cache


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--benchmark", type=int, default=0, help="score N random unique pairs, report throughput, exit")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--r1-only", action="store_true", help="score only R1 hypotheses (if CPU is too slow)")
    parser.add_argument("--allow-heldout", action="store_true")
    parser.add_argument("--heldout-only", action="store_true",
                        help="score only held-out source groups; writes heldout_trajectory_scores.csv")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    if args.heldout_only:
        allowed = {"heldout"}
    else:
        allowed = GATE_SETS | ({"heldout"} if args.allow_heldout else set())
    rows = load_rows(allowed)
    assert args.allow_heldout or args.heldout_only or all(r["set"] != "heldout" for r in rows)
    out_name = "heldout_trajectory_scores.csv" if args.heldout_only else "trajectory_scores.csv"
    built = []
    unique = {}
    for r in rows:
        b = build_pairs(r["view"])
        if args.r1_only:
            keep = {b["hyp"]["r1_decl"], b["hyp"]["r1_qa"]}
            b["pairs"] = [p for p in b["pairs"] if p[1] in keep]
        built.append(b)
        for premise, claim in b["pairs"]:
            unique.setdefault(pair_key(premise, claim), (premise, claim))
    r1_keys = {pair_key(p, c) for b in built for p, c in b["pairs"] if c in (b["hyp"]["r1_decl"], b["hyp"]["r1_qa"])}
    print(json.dumps({"trajectories": len(rows), "pair_instances": sum(len(b["pairs"]) for b in built),
                      "unique_pairs": len(unique), "unique_r1_pairs": len(r1_keys),
                      "multi_chunk_trajectories": sum(len(b["chunks"]) > 1 for b in built)}), flush=True)

    from frec.entailment import MiniCheckScorer
    scorer = MiniCheckScorer(threads=args.threads)
    cache_path = OUT / "pair_cache.jsonl"
    cache = load_cache(cache_path)

    if args.benchmark:
        keys = sorted(unique)
        sample = random.Random(11768).sample(keys, min(args.benchmark, len(keys)))
        scorer([unique[sample[0]]])  # warm-up
        start = time.perf_counter()
        scorer([unique[k] for k in sample], batch_size=args.batch_size)
        elapsed = time.perf_counter() - start
        rate = len(sample) / elapsed
        todo = [k for k in unique if k not in cache]
        todo_r1 = [k for k in r1_keys if k not in cache]
        print(json.dumps({"benchmark_pairs": len(sample), "seconds": round(elapsed, 1),
                          "pairs_per_second": round(rate, 2),
                          "estimated_hours_all_uncached": round(len(todo) / rate / 3600, 2),
                          "estimated_hours_r1_uncached": round(len(todo_r1) / rate / 3600, 2)}), flush=True)
        return

    # R1 pairs first so that a slow run still yields the primary representation.
    todo = sorted((k for k in unique if k not in cache), key=lambda k: (k not in r1_keys, len(unique[k][0])))
    start = time.perf_counter()
    with open(cache_path, "a", encoding="utf8") as handle:
        step = args.batch_size * 8
        for i in range(0, len(todo), step):
            keys = todo[i:i + step]
            probs = scorer([unique[k] for k in keys], batch_size=args.batch_size)
            for k, p in zip(keys, probs):
                cache[k] = p
                handle.write(json.dumps({"key": k, "p": p}) + "\n")
            handle.flush()
            done = i + len(keys)
            rate = done / (time.perf_counter() - start)
            print(f"{done}/{len(todo)} pairs, {rate:.2f}/s, eta {(len(todo) - done) / rate / 60:.0f} min", flush=True)

    out_rows = []
    for r, b in zip(rows, built):
        scores = aggregate(b, lambda premise, claim: cache[pair_key(premise, claim)])
        if args.r1_only:
            scores.update(r2_n_claims=None, r2_product=None, r2_min=None, r2_frechet_lower=None,
                          r2_frechet_upper=None, r2_mean=None, r2_claim_scores=None)
        out_rows.append({"tag": r["tag"], "item_id": r["item_id"], "set": r["set"], "condition": r["condition"],
                         **{k: (json.dumps(v) if isinstance(v, list) else v) for k, v in scores.items()},
                         "short_answer": b["hyp"]["short_answer"], "r1_decl_text": b["hyp"]["r1_decl"],
                         "r1_qa_text": b["hyp"]["r1_qa"], "r2_claims": json.dumps(b["claims"])})
    fields = list(out_rows[0])
    with open(OUT / out_name, "w", newline="", encoding="utf8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(out_rows)
    print(json.dumps({"scored_trajectories": len(out_rows), "model_seconds": round(time.perf_counter() - start, 1)}))


if __name__ == "__main__":
    main()
