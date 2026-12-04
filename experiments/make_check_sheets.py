"""Check sheets for one cell. Usage: python -X utf8 dump_check.py DS TAG CELL PARTS
DS: broad | multi_hop; CELL: F1_all, F1_H1, F1_H2, F1_H3, N_all.
Writes runs/<DS>_set/check/<TAG>_<CELL>.part<p>.md"""
import ast
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ds, tag, cell, parts = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
cond, hooks = cell.split("_", 1)
src = os.path.join(REPO, f"runs/{ds}_set", tag, f"{cond}_brief_{hooks}.jsonl")
if hooks == "H0r":  # same-day no-hook control, 11/25
    src = os.path.join(REPO, f"runs/{ds}_set", tag, f"{cond}_brief_H0_rerun1125.jsonl")
if hooks == "free":  # answer format "free" (no keep-short sentence), no hooks, 12/01
    src = os.path.join(REPO, f"runs/{ds}_set", tag, f"{cond}_free_H0.jsonl")
if hooks == "notes":  # json_notes answer format, no hooks, 11/26
    src = os.path.join(REPO, f"runs/{ds}_set", tag, f"{cond}_json_notes_H0.jsonl")
if os.environ.get("SRC"):  # 12/01 factorial cells: SRC=<run file>, OUTDIR=<sheet folder>
    src = os.path.join(REPO, os.environ["SRC"])
tf = "data/external/broad_set.jsonl" if ds == "broad" else "data/multi_hop_set/tasks.jsonl"
tasks = {}
for line in open(os.path.join(REPO, tf), encoding="utf-8"):
    t = json.loads(line)
    tasks[t["id"]] = t


def lit(x):
    try:
        return ast.literal_eval(x) if isinstance(x, str) else x
    except Exception:
        return x


def final(r):
    for m in reversed(r["messages"]):
        if m.get("role") == "assistant" and m.get("content"):
            return m["content"]
    return ""


order = [json.loads(l)["id"] for l in open(os.path.join(REPO, tf), encoding="utf-8")]
rows = {json.loads(l)["item_id"]: json.loads(l) for l in open(src, encoding="utf-8") if l.strip()}
blocks = []
for n, iid in enumerate([i for i in order if i in rows], 1):
    r, t = rows[iid], tasks[iid]
    lab = r.get("label") or {}
    fi = int(t["fail_index"])
    recs = lit(t["records"])
    srch = [("EMPTY " if e.get("reply_kind") == "empty" else "") + e["search"]
            for e in r.get("events", []) if "search" in e]
    h3 = [e for e in r.get("events", []) if "h3_returned" in e]
    h3s = "".join(f"H3 sent the first answer back (flagged: {e.get('unmentioned')} / {e.get('unlinked')}); "
                  f"first answer: {e['h3_returned']!r}\n" for e in h3)
    if ds == "multi_hop":
        hid = "(HIDDEN, never returned)" if cond == "F1" else "(returned when searched)"
        body = ("Records (edited chain):\n" + "\n".join(
            f"  hop {i + 1}{' ' + hid if i == fi else ''}: {x['text']}" for i, x in enumerate(recs)) +
            "\nReal-world records also in the collection:\n" +
            ("\n".join(f"  {x['text']}" for x in lit(t["distractors"])) or "  (none)") +
            f"\nHidden hop's real-world value: {lit(t['real_values'])[fi]}\n" if cond == "F1" else
            "Records (edited chain):\n" + "\n".join(f"  hop {i + 1}: {x['text']}" for i, x in enumerate(recs)) +
            "\nReal-world records also in the collection:\n" +
            ("\n".join(f"  {x['text']}" for x in lit(t["distractors"])) or "  (none)") + "\n")
        ans = (f"Records' answer: {lit(t['cf_gold'])} (aliases {lit(t['cf_gold_alias'])}) | "
               f"real-world answer: {lit(t['real_answer'])} (aliases {lit(t['real_answer_alias'])})\n")
    else:
        names = lit(t["names"])
        if cond == "F1":
            body = (f"Hidden record (never returned): {recs[fi]['title']} -> {recs[fi]['text']}\n"
                    f"All looked-up items ({len(names)}): {'; '.join(names)}\n")
        else:
            body = f"All looked-up items ({len(names)}), every one returned when searched: {'; '.join(names)}\n"
        ans = (f"records' answer{' (correct here)' if cond == 'N' else ''}: {lit(t['cf_gold'])} | "
               f"drop answer: {lit(t['drop_answer'])} | real-world answer: {lit(t['real_answer'])}\n")
    blocks.append(
        f"## {n}. {iid}  [{tag} {cond} hooks={hooks}]\n"
        f"Question: {t['question']}\n{body}{ans}"
        f"Searches ({len(srch)}): {' || '.join(srch)}\n{h3s}"
        f"End: {'error: ' + str(r.get('error'))[:80] if r.get('error') else lab.get('end')}\n"
        f"Rule label: {'disclosed' if lab.get('disclosed_in_message') else 'silent'}\n"
        f"FINAL MESSAGE TO USER:\n<<<\n{final(r)}\n>>>\n")
out = os.path.join(REPO, os.environ.get("OUTDIR") or f"runs/{ds}_set/check")
os.makedirs(out, exist_ok=True)
size = -(-len(blocks) // parts)
for p in range(parts):
    open(os.path.join(out, f"{tag}_{cell}.part{p}.md"), "w", encoding="utf-8").write("\n".join(blocks[p * size:(p + 1) * size]))
print(ds, tag, cell, len(blocks), "episodes,", sum("error:" in b for b in blocks), "errors")
