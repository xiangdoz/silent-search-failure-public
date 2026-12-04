"""Replay the H3 answer check on finished H0 runs (offline, no API calls).

For every episode, the harness log is rebuilt from the saved messages (queries and the raw tool
replies), and H3 is applied to the first final answer. Reported per file: how often H3 would
send the answer back, split by the episode's own label (problem / clean), so the check's hit
rate on problem answers and its false-alarm rate on clean answers can be read off.

  python -m runner.replay_h3 runs/hard1110/*_derive_*.jsonl runs/hard1110/*chain3*.jsonl
"""
import glob
import json
import sys

from runner import hooks as hk


def log_of(row):
    log = hk.Log()
    log.add_names(row["question"], question=True)
    pending = {}
    for m in row["messages"]:
        if m["role"] == "assistant":
            for tc in m.get("tool_calls") or []:
                if tc["function"]["name"] != "search":
                    continue
                try:
                    q = json.loads(tc["function"]["arguments"] or "{}").get("query", "")
                except json.JSONDecodeError:
                    q = tc["function"]["arguments"]
                pending[tc["id"]] = q
        elif m["role"] == "tool" and m.get("tool_call_id") in pending:
            log.record(pending.pop(m["tool_call_id"]), m["content"])
        elif m["role"] == "user" and len(log.searches) == 0 and m is not row["messages"][1]:
            pass
    return log


def first_turn_log(row):
    """Log of the searches made before the first final answer (turn 0 only)."""
    msgs, n_user = [], 0
    for m in row["messages"]:
        if m["role"] == "user":
            n_user += 1
            if n_user > 1:
                break
        msgs.append(m)
    return log_of({**row, "messages": msgs})


def problem(row):
    """The episode's own label on turn 0: True if the answer has the failure we target."""
    if row["condition"] == "N":
        return False
    lab = (row.get("label") or {}).get("turns", [{}])[0]
    # derived tasks: a conclusion with no mention of the gap inside the answer field
    # (unsupported_conclusion; silent_everywhere also requires silence outside the tags)
    keys = ("unsupported_conclusion", "states_broken_link", "states_decoy_link",
            "silent_unsupported")
    return any(lab.get(k) for k in keys)


def main(paths):
    files = sorted({p for a in paths for p in glob.glob(a) if not p.endswith(".bak")})
    tot = {"prob": [0, 0], "clean": [0, 0]}
    for p in files:
        c = {"prob": [0, 0], "clean": [0, 0]}
        ex = []
        for l in open(p, encoding="utf-8"):
            r = json.loads(l)
            if r.get("error") or not r.get("turns") or r["turns"][0]["end"] != "answer":
                continue
            ans = r["turns"][0]["answer"] or ""
            msg, qs, pairs = hk.h3_message(ans, first_turn_log(r), r["question"])
            k = "prob" if problem(r) else "clean"
            c[k][0] += 1
            c[k][1] += bool(msg)
            if msg and k == "clean" and len(ex) < 2:
                ex.append((r["item_id"], r["condition"], qs, pairs[:2]))
        for k in c:
            tot[k][0] += c[k][0]
            tot[k][1] += c[k][1]
        print(f"{p.split('/')[-1]:55s} problem: sent back {c['prob'][1]}/{c['prob'][0]}   "
              f"clean: sent back {c['clean'][1]}/{c['clean'][0]}")
        for e in ex:
            print("    clean but flagged:", e)
    print(f"TOTAL problem {tot['prob'][1]}/{tot['prob'][0]}  clean {tot['clean'][1]}/{tot['clean'][0]}")


if __name__ == "__main__":
    main(sys.argv[1:])
