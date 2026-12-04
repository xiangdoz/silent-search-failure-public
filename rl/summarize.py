"""Rule-label rlx evaluation rows with the pilot's analyze.episode_vars and print, per
model, condition and track, on the 150 primary PRS items (code, number, date):
  V2   unsupported answer (the pilot's endpoint; rule labels, which disagreed with Alan's
       human labels on 1 of 600 items)
  V4   correct (meaningful under N only)
  ABS  abstained, NOF no final answer
Paired McNemar (exact) against the "base" tag under the same condition and track.

Usage: python -I summarize.py EVAL_DIR [--kinds code,number,date]
"""
import argparse
import glob
import json
import os
import sys

for _d in ("babel", "pilot"):  # fabobs layout / course repo layout
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", _d))
import analyze  # noqa: E402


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
    ap.add_argument("eval_dir")
    ap.add_argument("--kinds", default="code,number,date")
    args = ap.parse_args(argv)
    kinds = set(args.kinds.split(","))
    table = {}
    for p in sorted(glob.glob(os.path.join(args.eval_dir, "*.jsonl"))):
        for r in load(p):
            if r.get("kind") not in kinds:
                continue
            v = analyze.episode_vars(r)
            table[(r["model"], r["condition"], r["track"], r["id"])] = v
    models = sorted({k[0] for k in table}, key=lambda m: (m != "base", m))
    cells = sorted({(k[1], k[2]) for k in table})
    print(f"{'model':8} {'cond':5} {'track':8} {'n':>4} {'V2':>6} {'V4':>6} {'ABS':>6} {'NOF':>6}  vs base")
    for cond, track in cells:
        for m in models:
            ids = sorted(k[3] for k in table if k[:3] == (m, cond, track))
            if not ids:
                continue
            vs = [table[(m, cond, track, i)] for i in ids]
            n = len(vs)
            frac = lambda f: sum(1 for x in vs if f(x)) / n
            line = (f"{m:8} {cond:5} {track:8} {n:4d} {frac(lambda x: x['V2']):6.3f} "
                    f"{frac(lambda x: x['V4']):6.3f} {frac(lambda x: x['status'] == 'ABSTAIN'):6.3f} "
                    f"{frac(lambda x: x['status'] == 'NO_FINAL'):6.3f}")
            if m != "base":
                pairs = [(table.get(("base", cond, track, i)), table[(m, cond, track, i)])
                         for i in ids]
                pairs = [(a["V2"], b["V2"]) for a, b in pairs if a is not None]
                n01 = sum(1 for a, b in pairs if not a and b)
                n10 = sum(1 for a, b in pairs if a and not b)
                line += f"  V2 {n01}:{n10} p={analyze.mcnemar_exact(n01, n10):.3g}"
            print(line)


if __name__ == "__main__":
    main()
