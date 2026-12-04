"""Recompute labels of existing runner rows with the current rules (no API call).

Usage: python -m runner.relabel FILE.jsonl [...]   (rewrites each file in place, keeps a .bak)
Multi-record rows are rebuilt from their task id, so the task must still be buildable from the
items file recorded below (data/prs_dev.jsonl or data/prs_calib.jsonl).
"""
import json
import os
import shutil
import sys

from runner import chain, multi
from runner.label import label_row

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def tasks_index():
    idx = {}
    for name in ("prs_dev.jsonl", "prs_calib.jsonl"):
        items = [json.loads(l) for l in open(os.path.join(ROOT, "data", name), encoding="utf-8")]
        for k in (1, 3, 5, 6):
            for fmt in ("list", "report", "derive", "action"):
                for t in multi.build_tasks(items, k, fmt_style=fmt):
                    idx.setdefault((name, t["id"]), t)
    return idx


def main(paths):
    idx = tasks_index()
    for p in paths:
        rows = [json.loads(l) for l in open(p, encoding="utf-8")]
        src = "prs_dev.jsonl" if ("hard" in p or "dev" in p) else "prs_calib.jsonl"
        files = {}
        for r in rows:
            if r.get("error"):
                continue
            if r.get("task_file"):              # prebuilt tasks come from the file
                if r["task_file"] not in files:
                    fp = os.path.join(ROOT, r["task_file"])
                    files[r["task_file"]] = {t["id"]: t for t in map(json.loads, open(fp, encoding="utf-8"))}
                t = files[r["task_file"]][r["item_id"]]
                if t["mode"] == "real":
                    from runner.real import label_real
                    r["label"] = label_real(r, t)
                else:
                    r["label"] = chain.label_chain(r, t) if t["mode"] == "chain" else multi.label_task(r, t)
            elif r.get("chain"):
                hops = 3 if r["item_id"].startswith("chain3_") else 4
                n = int(r["item_id"].rsplit("_", 1)[1]) + 1
                t = chain.build_chains(max(n, 12), hops=hops)[n - 1]
                assert t["entities"] == r["chain"]["entities"], (p, r["item_id"])
                r["label"] = chain.label_chain(r, t)
            elif r.get("task"):
                key = (src, r["item_id"])
                if key not in idx:              # task ids before the format suffix (11/10)
                    key = (src, r["item_id"].replace(f"_k{r['task']['k']}_", f"_k{r['task']['k']}_list_"))
                t = idx[key]
                assert t["names"] == r["task"]["names"], (p, r["item_id"])
                r["label"] = multi.label_task(r, t)
            else:
                r["label"] = label_row(r)
        shutil.copy(p, p + ".bak")
        with open(p, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print("relabelled", p, len(rows))


if __name__ == "__main__":
    main(sys.argv[1:])
