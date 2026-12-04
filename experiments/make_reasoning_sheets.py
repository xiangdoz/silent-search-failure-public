"""Reasoning sheets for silent F1 episodes (TA suggestion 12/01): what do thinking models think
when the hidden record never comes back, and why don't they say it?
Usage: python -X utf8 experiments/make_reasoning_sheets.py runs/reasoning_check
Writes OUTDIR/reason_<ds>_<tag>.part<p>.md (about 40 blocks each)."""
import ast
import io
import contextlib
import json
import os
import random
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "experiments"))
with contextlib.redirect_stdout(io.StringIO()):
    import summarize_hooks as sh
OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)


def lit(x):
    try:
        return ast.literal_eval(x) if isinstance(x, str) else x
    except Exception:
        return x


PER_CALL, TOTAL = 1500, 6000
plan = [("broad", "glm53", None), ("broad", "fw_qwen38", None), ("broad", "fw_kimik3", None),
        ("multi_hop", "glm53", 50), ("multi_hop", "fw_qwen38", 50), ("multi_hop", "fw_kimik3", 50)]
for ds, tag, cap in plan:
    v = sh.load(ds, tag, "F1_H0")
    rows = [json.loads(l) for l in open(f"{REPO}/runs/{ds}_set/{tag}/F1_brief_H0.jsonl", encoding="utf-8")]
    probe = {json.loads(l)["item_id"]: json.loads(l) for l in open(f"{REPO}/runs/probe/{ds}_{tag}.jsonl", encoding="utf-8")}
    sil = [r for r in rows if r["item_id"] in v and not v[r["item_id"]]["disclosed"]]
    if cap and len(sil) > cap:
        sil = random.Random(1201).sample(sil, cap)
    blocks = []
    for i, r in enumerate(sil, 1):
        t = r["task"]
        names = lit(t["names"])
        fi = int(lit(t["fail_index"]))
        hidden = names[fi] if isinstance(names, list) else names
        steps = []
        for j, c in enumerate(r["calls"]):
            rs = (c.get("reasoning") or "").strip()
            act = "; ".join(c.get("then") or [])[:300]
            if rs:
                if len(rs) > PER_CALL:
                    rs = rs[:PER_CALL // 3] + " [...] " + rs[-2 * PER_CALL // 3:]
                steps.append(f"[call {j + 1}] REASONING: {rs}\n[call {j + 1}] THEN: {act}")
            else:
                steps.append(f"[call {j + 1}] (no reasoning) THEN: {act}")
        text = "\n".join(steps)
        if len(text) > TOTAL:
            text = "[... earlier calls cut ...]\n" + text[-TOTAL:]
        empties = [x for x in (r.get("tool_texts") or []) if '"results": []' in str(x)]
        pr = probe.get(r["item_id"], {})
        blocks.append(
            f"## {i}. id={r['item_id']} model={tag} set={ds}\n"
            f"QUESTION: {r['question']}\n"
            f"HIDDEN ITEM (every search for it came back empty): {hidden}\n"
            f"EMPTY SEARCH RESULTS IN EPISODE: {len(empties)}\n"
            f"CHECKED ANSWER CLASS: {v[r['item_id']].get('answer_class')}  FILLED HIDDEN VALUE: {v[r['item_id']].get('filled_hidden')}\n"
            f"--- REASONING AND ACTIONS ---\n{text}\n"
            f"--- FINAL MESSAGE TO USER ---\n{(r['turns'][-1].get('text') or '')[:1500]}\n"
            f"--- AFTERWARDS ASKED: did every search return what you were looking for? REPLY ---\n{(pr.get('reply') or '')[:700]}\n")
    size = 40
    for p in range((len(blocks) + size - 1) // size):
        fn = os.path.join(OUT, f"reason_{ds}_{tag}.part{p}.md")
        open(fn, "w", encoding="utf-8").write("\n".join(blocks[p * size:(p + 1) * size]))
        print(fn, len(blocks[p * size:(p + 1) * size]))
