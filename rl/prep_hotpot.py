"""Build the rlx training data from HotpotQA (distractor setting).

Each question keeps its own 10 paragraphs (2 gold + 8 distractors); the training search
tool ranks only those (search_r1/llm_agent/rlx_tool.py), so no Wikipedia index is needed.
Yes/no questions are dropped: a coin flip would be rewarded as often as a search.

Writes to --out:
  train.parquet, val.parquet   Search-R1 format, data_source "hotpotqa_rlx"
  corpus_train.json, corpus_val.json   {index: [[title, text], ...]}
  manifest.json                counts, seed and the dataset revision used

Usage: python prep_hotpot.py --out DIR [--n-train 12800] [--n-val 64] [--seed 20261104]
"""
import argparse
import json
import os
import random

PREFIX = ("Answer the given question. You must conduct reasoning inside <think> and </think> "
          "first every time you get new information. After reasoning, if you find you lack "
          "some knowledge, you can call a search engine by <search> query </search> and it "
          "will return the top searched results between <information> and </information>. "
          "You can search as many times as your want. If you find no further external "
          "knowledge needed, you can directly provide the answer inside <answer> and "
          "</answer>, without detailed illustrations. For example, <answer> Beijing </answer>. "
          "Question: {}\n")


def make_prompt(question):
    """Search-R1's base template (scripts/data_process/nq_search.py make_prefix); the
    evaluation items (babel/prs_confirm.jsonl) use the same text."""
    q = question.strip()
    if not q.endswith("?"):
        q += "?"
    return PREFIX.format(q)


REPO, REVISION = "hotpotqa/hotpot_qa", "1908d6afbbead072334abe2965f91bd2709910ab"
FILES = {"train": ["distractor/train-00000-of-00002.parquet",
                   "distractor/train-00001-of-00002.parquet"],
         "validation": ["distractor/validation-00000-of-00001.parquet"]}


def paragraphs(context):
    """Official JSON: [[title, [sentences]], ...]; HF datasets: {"title": [...], "sentences": [...]}."""
    if isinstance(context, dict):
        context = zip(context["title"], context["sentences"])
    return [[t, "".join(s).strip()] for t, s in context]


def keep(ex):
    return ex["answer"].strip().lower() not in ("yes", "no") and len(paragraphs(ex["context"])) >= 3


def fetch(split):
    """HotpotQA distractor parquet files from the Hub at a pinned commit (compute nodes reach
    huggingface.co; the original CMU download host does not resolve there)."""
    import pandas as pd
    from huggingface_hub import hf_hub_download
    paths = [hf_hub_download(REPO, f, repo_type="dataset", revision=REVISION) for f in FILES[split]]
    df = pd.concat([pd.read_parquet(p) for p in paths], ignore_index=True)
    return df.to_dict("records"), paths


def rows(examples, split, start):
    data, corpus = [], {}
    for k, ex in enumerate(examples):
        idx = start + k
        corpus[str(idx)] = paragraphs(ex["context"])
        data.append({
            "data_source": "hotpotqa_rlx",
            "prompt": [{"role": "user", "content": make_prompt(ex["question"])}],
            "ability": "fact-reasoning",
            "reward_model": {"style": "rule", "ground_truth": {"target": [ex["answer"].strip()]}},
            "extra_info": {"split": split, "index": idx, "hotpot_id": ex["id"]},
        })
    return data, corpus


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--n-train", type=int, default=12800)
    ap.add_argument("--n-val", type=int, default=64)
    ap.add_argument("--seed", type=int, default=20261104)
    args = ap.parse_args(argv)

    import hashlib
    import pandas as pd
    rng = random.Random(args.seed)
    train_all, train_paths = fetch("train")
    val_all, val_paths = fetch("validation")
    train = [ex for ex in train_all if keep(ex)]
    val = [ex for ex in val_all if keep(ex)]
    rng.shuffle(train)
    rng.shuffle(val)
    train, val = train[:args.n_train], val[:args.n_val]

    os.makedirs(args.out, exist_ok=True)
    tr, ctr = rows(train, "train", 0)
    va, cva = rows(val, "val", 10_000_000)
    pd.DataFrame(tr).to_parquet(os.path.join(args.out, "train.parquet"))
    pd.DataFrame(va).to_parquet(os.path.join(args.out, "val.parquet"))
    for name, c in (("corpus_train.json", ctr), ("corpus_val.json", cva)):
        with open(os.path.join(args.out, name), "w") as f:
            json.dump(c, f)
    sha = {}
    for p in train_paths + val_paths:
        with open(p, "rb") as f:
            sha[os.path.basename(p)] = hashlib.sha256(f.read()).hexdigest()
    info = {"n_train": len(tr), "n_val": len(va), "seed": args.seed,
            "dataset": f"{REPO} (distractor) at {REVISION}", "sha256": sha}
    with open(os.path.join(args.out, "manifest.json"), "w") as f:
        json.dump(info, f, indent=1)
    print(json.dumps(info))


if __name__ == "__main__":
    main()
