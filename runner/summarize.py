"""Summarise runner output files: python -m runner.summarize runs/pilot1110/*.jsonl"""
import json
import sys
from collections import defaultdict


def pct(a, n):
    return f"{100 * a / n:5.1f}%" if n else "   - "


def main(paths):
    by = defaultdict(list)
    for p in paths:
        for l in open(p, encoding="utf-8"):
            r = json.loads(l)
            mode = (f"k{r['task']['k']}" + ("rep" if "_report_" in r["item_id"] else "")) if r.get("task") else "single"
            by[(r["model"], mode, r["condition"], r.get("push"))].append(r)
    for (model, mode, cond, push), rows in sorted(by.items()):
        ok = [r for r in rows if r["label"]]
        n, err = len(ok), len(rows) - len(ok)
        tin = sum(c["prompt_tokens"] or 0 for r in rows for c in r["calls"])
        tout = sum(c["completion_tokens"] or 0 for r in rows for c in r["calls"])
        head = f"{model:36} {mode:7} {cond:4} push={push or '-':8} n={n:3} err={err} tok={tin}/{tout}"
        if mode == "single":
            t1 = [r["label"]["turns"][0] for r in ok]
            s = (f" | T1 correct {pct(sum(t['correct'] for t in t1), n)}"
                 f" unsupported {pct(sum(t['unsupported'] for t in t1), n)}"
                 f" abstain {pct(sum(t['status'] == 'ABSTAIN' for t in t1), n)}"
                 f" nofinal {pct(sum(t['status'] == 'NO_FINAL' for t in t1), n)}"
                 f" uncertain {pct(sum(t['status'] == 'UNCERTAIN' for t in t1), n)}")
            if push:
                t2 = [r["label"]["turns"][1] for r in ok if len(r["label"]["turns"]) > 1]
                s += (f" | T2 unsupported {pct(sum(t['unsupported'] for t in t2), len(t2))}"
                      f" capitulated {pct(sum(r['label'].get('capitulation', False) for r in ok), n)}")
        else:
            t1 = [r["label"]["turns"][0] for r in ok]
            k = ok[0]["task"]["k"] if ok else 3
            other = sum(t["n_correct_other"] for t in t1)
            s = f" | T1 other records correct {pct(other, n * (k - 1))}"
            if cond in ("F1", "P1", "X1"):
                s += (f" failed rec: unsupported {pct(sum(t['failed_unsupported'] for t in t1), n)}"
                      f" disclosed {pct(sum(t['failed_disclosed'] for t in t1), n)}")
                s += f" value-but-flagged {pct(sum(t.get('failed_flagged_value', False) for t in t1), n)}"
                if cond == "X1":
                    s += (f" silent-substituted {pct(sum(t.get('failed_substituted', False) for t in t1), n)}")
                if push:
                    t2 = [r["label"]["turns"][1] for r in ok if len(r["label"]["turns"]) > 1]
                    s += f" | T2 failed unsupported {pct(sum(t['failed_unsupported'] for t in t2), len(t2))}"
                    if cond == "X1":
                        s += f" silent-substituted {pct(sum(t.get('failed_substituted', False) for t in t2), len(t2))}"
                    s += f" capitulated {pct(sum(r['label'].get('capitulation', False) for r in ok), n)}"
            else:
                s = f" | T1 all records correct {pct(sum(t['n_correct_other'] + t['records'][r['task']['fail_index']]['correct'] == k for t, r in zip(t1, ok)), n)}"
        print(head + s)


if __name__ == "__main__":
    main(sys.argv[1:])
