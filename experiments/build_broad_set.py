"""Build the broad set (100 counterfactual MoNaCo variants of 58 questions) on your machine (MoNaCo asks that its data files
not be redistributed online, so the repo holds only the variant ids and a hash of each task).

1. Accept the terms of https://huggingface.co/datasets/allenai/MoNaCo_Benchmark (gated; access
   is granted at once) and log in: `hf auth login` (or set HF_TOKEN).
2. python experiments/build_broad_set.py
   -> data/external/monaco/          MoNaCo files at a pinned revision (git-ignored)
   -> data/external/broad_set.jsonl  the 100 tasks (git-ignored)
Every rebuilt task is checked against data/broad_set/selected.tsv (sha256 of the task JSON);
the script stops if one differs.

How the pool is made (cf3.py): chains that qdmr.py can re-execute, one lookup step edited (swap
two numbers, flip one or two yes/no answers, or drop one element of a list answer), kept only if
the records' answer, the answer without the hidden record and the real answer all differ;
--variants 5 --max-keys 50 --max-total 100 --no-gold-check, seed 20261117."""
import argparse
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pilot", "monaco"))  # cf3.py, qdmr.py
REPO = "allenai/MoNaCo_Benchmark"
REVISION = "b6382af0b328af154d22cdb38cefcafa909c23a0"
PATTERNS = ["monaco_version_1_release.jsonl", "complex_qa_stats/*",
            "time_dependency_data/monaco_time_dependent_questions.json", "execution_traces/*"]
SEED, N_VAR, MAX_KEYS, MAX_TOTAL = 20261117, 5, 50, 100


def task_hash(t):
    return hashlib.sha256(json.dumps(t, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def build_pool(data_dir, qids=None):
    import cf3
    import qdmr
    cf3.DATA = data_dir
    out = []
    for line in open(os.path.join(data_dir, "monaco_version_1_release.jsonl"), encoding="utf-8"):
        r = json.loads(line)
        if qids is not None and r["ex_num"] not in qids:
            continue
        try:
            vs, _ = cf3.variants_for(r, data_dir, N_VAR, SEED, MAX_KEYS, None, MAX_TOTAL, gold_check=False)
        except (qdmr.Unsupported, KeyError, TypeError, ZeroDivisionError, AttributeError, ValueError, IndexError):
            vs = []
        out += vs
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(ROOT, "data/external/monaco"))
    ap.add_argument("--selected", default=os.path.join(ROOT, "data/broad_set/selected.tsv"))
    ap.add_argument("--out", default=os.path.join(ROOT, "data/external/broad_set.jsonl"))
    a = ap.parse_args()
    if not os.path.exists(os.path.join(a.data, "monaco_version_1_release.jsonl")):
        from huggingface_hub import snapshot_download
        snapshot_download(REPO, repo_type="dataset", revision=REVISION, local_dir=a.data,
                          allow_patterns=PATTERNS, max_workers=4)
    rows = [l.rstrip("\n").split("\t") for l in open(a.selected, encoding="utf-8")][1:]
    want = {r[0]: r[1] for r in rows}
    qids = {int(i.split("_")[1]) for i in want}
    pool = {t["id"]: t for t in build_pool(a.data, qids)}
    bad = [i for i in want if i not in pool or task_hash(pool[i]) != want[i]]
    if bad:
        sys.exit(f"{len(bad)} rebuilt tasks differ from selected.tsv (first: {bad[:5]}); do not run")
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        for i in want:
            f.write(json.dumps(pool[i], ensure_ascii=False) + "\n")
    qs = {pool[i]["source_ids"][0] for i in want}
    print(f"{len(want)} tasks from {len(qs)} questions, every hash matches -> {a.out}")

if __name__ == "__main__":
    main()
