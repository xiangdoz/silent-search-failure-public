"""Broad set: paired comparisons clustered by source MoNaCo question (100 variants of 57 questions).

For each pair of cells (same model, F1): per-question difference in silent count (cell A minus cell B),
then (1) a sign-flip permutation test on the 57 per-question differences (200,000 random flips,
two-sided) and (2) a cluster bootstrap 95% interval for the difference in silent tasks per 100.
Labels: the checked labels read by experiments/summarize_hooks.load.
Usage: python -X utf8 experiments/stats_broad_clustered.py
"""
import importlib.util
import os
import random
import re
import sys
import io
import contextlib

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("sh", os.path.join(REPO, "experiments", "summarize_hooks.py"))
sh = importlib.util.module_from_spec(spec)
with contextlib.redirect_stdout(io.StringIO()):
    spec.loader.exec_module(sh)

PAIRS = [("F1_H0", "F1_notes"), ("F1_H0", "F1_all"), ("F1_H0", "F1_H1")]
rng = random.Random(20261126)


def cluster(i):
    return re.sub(r"_cf\d+$", "", i)


print("model A B silentA silentB clusters diff_per100 boot95 perm_p mcnemar_p")
for tag, name in sh.MODELS:
    for a, b in PAIRS:
        A, B = sh.load("broad", tag, a), sh.load("broad", tag, b)
        if not A or not B:
            continue
        ids = sorted(set(A) & set(B))
        groups = {}
        for i in ids:
            groups.setdefault(cluster(i), []).append(i)
        d = [sum(sh.silent(A[i]) - sh.silent(B[i]) for i in g) for g in groups.values()]
        sizes = [len(g) for g in groups.values()]
        obs = sum(d)
        n = len(ids)
        flips = 200000
        hits = sum(abs(sum(x if rng.random() < 0.5 else -x for x in d)) >= abs(obs) for _ in range(flips))
        perm_p = (hits + 1) / (flips + 1)
        gl = list(zip(d, sizes))
        boots = []
        for _ in range(10000):
            s = [gl[rng.randrange(len(gl))] for _ in gl]
            boots.append(100 * sum(x for x, _ in s) / sum(m for _, m in s))
        boots.sort()
        lo, hi = boots[249], boots[9749]
        n10, n01, mp = sh.mcnemar(A, B)
        print(name, a, b, sum(map(sh.silent, A.values())), sum(map(sh.silent, B.values())), len(groups),
              round(100 * obs / n, 1), f"[{lo:.1f}, {hi:.1f}]", f"{perm_p:.1e}", f"{mp:.1e}")
