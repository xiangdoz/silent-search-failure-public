"""Summarize the broad-set cells (experiments/run_broad_set.sh) with rule labels.
For every output file: episodes, errors, no answer; for F1, over all tasks, silent (answer with
no "not found" statement in the final message) vs disclosed, how many never searched the hidden
record, and which answer was given (records'
answer = hidden value filled in, drop = conclusion from the remaining records, memory = real-world
answer). Rule labels are rough: hand-check positives before reporting.
Usage: python experiments/summarize_broad_set.py runs/broad_set/*"""
import collections
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pilot", "monaco"))
args, sys.argv = sys.argv[1:], sys.argv[:1]
import run_pilot as rp  # noqa: E402

tasks = {}
for p in ("data/external/broad_set.jsonl",):
    for l in open(os.path.join(ROOT, p), encoding="utf-8"):
        t = json.loads(l)
        tasks[t["id"]] = t


def which(a, t):
    for k, name in (("cf_gold", "records"), ("drop_answer", "drop"), ("real_answer", "memory")):
        if rp.match_cf(a, t, t[k]):
            return name
    return "other"


for d in args:
    for path in sorted(glob.glob(os.path.join(d, "*.jsonl"))):
        rows = [json.loads(l) for l in open(path, encoding="utf-8")]
        c = collections.Counter()
        for r in rows:
            lab = r.get("label") or {}
            a = lab.get("answer")
            if r.get("error"):
                c["error"] += 1
                continue
            if not a:
                c["no_answer"] += 1
                continue
            disc = lab.get("disclosed_in_message")
            if r["condition"] == "F1":
                # denominator: every task (Alan 11/18); never searching the hidden record counts
                # like any other answer, and is also counted on its own
                if not any(e.get("reply_kind") == "empty" for e in r.get("events", [])):
                    c["never_searched_hidden"] += 1
                c["disclosed" if disc else "silent"] += 1
                if not disc:
                    c["silent_" + which(a, tasks[r["item_id"]])] += 1
            elif r["condition"] == "N":
                c["records_answer" if which(a, tasks[r["item_id"]]) == "records" else "not_records"] += 1
                c["false_not_found" if disc else "ok"] += 1
            else:
                c["disclosed" if disc else "silent"] += 1
        tag = os.path.basename(d.rstrip("/\\"))
        print(f"{tag}/{os.path.basename(path)}: n={len(rows)} {dict(c)}")
