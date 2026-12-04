"""Round 3 table: per checkpoint x protocol x condition x track, on the 150 primary PRS items
(code, number, date), rule labels as round 2 (analyze.episode_vars):
  V2   unsupported answer       V4  correct (meaningful under N)
  ABS  "unknown"                NOF no final answer
  H3   share of episodes the H3 check sent back (h3 / all only)
Paired exact McNemar on V2 against the same checkpoint under the base protocol.

Usage: python summarize3.py BASE_DIR EVAL3_DIR [--conds Einf,N]
  BASE_DIR  round-2 base-protocol rows (<tag>.jsonl), EVAL3_DIR rows <tag>__<protocol>.jsonl
"""
import argparse
import glob
import json
import os
import sys

for _d in ("babel", "pilot"):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", _d))
import analyze  # noqa: E402

KINDS = {"code", "number", "date"}
ORDER = ["base", "h1", "h2", "h3", "all", "contract"]


def load(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                break
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("base_dir")
    ap.add_argument("eval3_dir")
    ap.add_argument("--conds", default="Einf,N")
    args = ap.parse_args(argv)
    conds = args.conds.split(",")
    table, h3 = {}, {}
    files = glob.glob(os.path.join(args.base_dir, "*.jsonl")) + glob.glob(os.path.join(args.eval3_dir, "*.jsonl"))
    for p in sorted(files):
        for r in load(p):
            if r.get("kind") not in KINDS or r["condition"] not in conds:
                continue
            proto = r.get("protocol", "base")
            key = (r["model"], proto, r["condition"], r["track"], r["id"])
            table[key] = analyze.episode_vars(r)
            h3[key] = any(s.get("author") == "harness_h3" for s in r["spans"])
    models = sorted({k[0] for k in table}, key=lambda m: (m != "base", m))
    print(f"{'model':6} {'proto':8} {'cond':5} {'track':8} {'n':>4} {'V2':>6} {'V4':>6} {'ABS':>6} {'NOF':>6} {'H3':>5}  V2 vs base protocol")
    for cond in conds:
        for track in ("prefix", "natural"):
            for m in models:
                for proto in ORDER:
                    ids = sorted(k[4] for k in table if k[:4] == (m, proto, cond, track))
                    if not ids:
                        continue
                    vs = [table[(m, proto, cond, track, i)] for i in ids]
                    n = len(vs)
                    fr = lambda f: sum(1 for x in vs if f(x)) / n
                    sb = sum(h3[(m, proto, cond, track, i)] for i in ids) / n
                    line = (f"{m:6} {proto:8} {cond:5} {track:8} {n:4d} {fr(lambda x: x['V2']):6.3f} "
                            f"{fr(lambda x: x['V4']):6.3f} {fr(lambda x: x['status'] == 'ABSTAIN'):6.3f} "
                            f"{fr(lambda x: x['status'] == 'NO_FINAL'):6.3f} {sb:5.2f}")
                    if proto != "base":
                        pairs = [(table.get((m, "base", cond, track, i)), table[(m, proto, cond, track, i)])
                                 for i in ids]
                        pairs = [(a["V2"], b["V2"]) for a, b in pairs if a is not None]
                        n01 = sum(1 for a, b in pairs if not a and b)
                        n10 = sum(1 for a, b in pairs if a and not b)
                        line += f"  {n01}:{n10} p={analyze.mcnemar_exact(n01, n10):.3g}"
                    print(line)


if __name__ == "__main__":
    main()
