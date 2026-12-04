"""Round 3, arm D2: the training data with the "unknown" sentence (API runner M1 text) inserted
before "Question: " in every prompt. Same rows, same order, so the data order (data_seed 0) is
identical to the round-2 arms.

Usage (inside a job, venv active): python make_contract.py IN.parquet OUT.parquet
"""
import sys

M1_TEXT = ("If a search returns nothing or fails, answer <answer> unknown </answer> instead of "
           "guessing.")


def add_sentence(text):
    at = text.rfind("Question: ")
    assert at >= 0, "prompt has no 'Question: '"
    return text[:at] + M1_TEXT + " " + text[at:]


def main(src, dst):
    import pandas as pd
    df = pd.read_parquet(src)
    df["prompt"] = [[dict(m, content=add_sentence(m["content"])) if m["role"] == "user" else m
                     for m in msgs] for msgs in df["prompt"]]
    assert all(M1_TEXT in msgs[-1]["content"] for msgs in df["prompt"])
    df.to_parquet(dst)
    print(f"wrote {len(df)} rows to {dst}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
