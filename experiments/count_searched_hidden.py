"""F1 episodes (brief format, no hooks) in which the agent searched for the hidden record, per model
and set. Under F1 only a search for the hidden record returns nothing, so an episode searched it iff
its search log has at least one empty reply. Source of 'searched for the hidden record in 94 to 100
of 100 broad tasks and in at least 98 of 100 chains' (report Sec. 5.2) and Gemma's 55 (App. F).
Usage: python -X utf8 experiments/count_searched_hidden.py"""
import glob
import json
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for ds in ("broad_set", "multi_hop_set"):
    for d in sorted(glob.glob(os.path.join(REPO, "runs", ds, "*"))):
        f = os.path.join(d, "F1_brief_H0.jsonl")
        if not os.path.exists(f):
            continue
        rows = {}
        for line in open(f, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                if r.get("condition") == "F1":
                    rows[r["item_id"]] = r  # a resumed run may repeat an item; keep the last
        n = sum(any(e.get("reply_kind") == "empty" for e in r.get("events", [])) for r in rows.values())
        print(f"{ds:14s} {os.path.basename(d):12s} searched hidden {n:3d} / {len(rows)}")
