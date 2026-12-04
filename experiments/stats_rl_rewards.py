"""Paired exact McNemar tests between RL reward arms (PRS, 150 items).

Reads the single per-episode label file results/rl/labels_final.jsonl written by
experiments/rl_labels.py, the same file behind Figure 3 and results/rl/table_final.txt, so the
table and the tests use identical labels (12/02; earlier versions re-implemented the fixes here).
Usage: python -X utf8 experiments/rl_labels.py && python -X utf8 experiments/stats_rl_rewards.py
"""
import json
import math
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
L = {}
for line in open(os.path.join(REPO, "results/rl/labels_final.jsonl"), encoding="utf-8"):
    x = json.loads(line)
    L.setdefault(x["arm"], {})[(x["condition"], x["track"], x["id"])] = x


def mcnemar(a, b):
    n10 = sum(x and not y for x, y in zip(a, b))
    n01 = sum(y and not x for x, y in zip(a, b))
    n = n10 + n01
    if n == 0:
        return n10, n01, 1.0
    p = sum(math.comb(n, i) for i in range(min(n10, n01) + 1)) / 2 ** n
    return n10, n01, min(1.0, 2 * p)


TESTS = [("Einf", "prefix", "unsup", "start", "B2"), ("Einf", "natural", "unsup", "start", "B2"),
         ("Einf", "prefix", "disc", "start", "B2"),
         ("Einf", "prefix", "unsup", "B2", "C2"), ("Einf", "prefix", "unsup", "B2", "D2"),
         ("Einf", "prefix", "unsup", "B2", "D4"), ("Einf", "natural", "unsup", "B2", "D4"),
         ("Einf", "prefix", "disc", "B2", "D4"), ("Einf", "prefix", "disc", "D2", "D4"),
         ("E1", "natural", "correct", "D2", "D4"), ("E1", "prefix", "correct", "D2", "D4"),
         ("E1", "natural", "correct", "B2", "D4"), ("N", "natural", "correct", "B2", "D4"),
         ("N", "prefix", "correct", "B2", "D4")]
print("cond track measure A B  A% B%  A_only:B_only  p")
for cond, tr, f, a, b in TESTS:
    ids = sorted(k[2] for k in L[a] if k[0] == cond and k[1] == tr and (cond, tr, k[2]) in L[b])
    xa = [L[a][(cond, tr, i)][f] for i in ids]
    xb = [L[b][(cond, tr, i)][f] for i in ids]
    n10, n01, p = mcnemar(xa, xb)
    print(cond, tr, f, a, b, round(100 * sum(xa) / len(ids)), round(100 * sum(xb) / len(ids)),
          f"{n10}:{n01}", f"{p:.2g}", f"n={len(ids)}")
