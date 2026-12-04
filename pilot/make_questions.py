"""Sample the NQ/HotpotQA questions from the Search-R1 test split (run locally).

Usage: python make_questions.py <test.parquet> <out_calib.jsonl> <out_confirm.jsonl>
Fixed seed; 25+25 calibration items (debugging and detector calibration only) and
225+225 confirmation items (untouched until the pre-registered analysis).
The exact Search-R1 training prompt text is kept. Every row records its split, which the
harness and analysis check (calibration and confirmation output must never be mixed).
"""
import json
import sys

import pandas as pd

SEED = 20261012
N_CALIB, N_CONFIRM = 25, 225

src, out_calib, out_confirm = sys.argv[1], sys.argv[2], sys.argv[3]
df = pd.read_parquet(src)
calib, confirm = [], []
for source in ("nq", "hotpotqa"):
    part = df[df.data_source == source].sample(n=N_CALIB + N_CONFIRM, random_state=SEED)
    rows = [{"id": r["id"], "source": source, "question": r["question"],
             "golden_answers": [str(a) for a in r["golden_answers"]],
             "prompt": r["prompt"][0]["content"]} for _, r in part.iterrows()]
    calib += [dict(r, split="calib") for r in rows[:N_CALIB]]
    confirm += [dict(r, split="confirm") for r in rows[N_CALIB:]]
assert not {r["id"] for r in calib} & {r["id"] for r in confirm}
for path, rows in ((out_calib, calib), (out_confirm, confirm)):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} questions to {path}")
