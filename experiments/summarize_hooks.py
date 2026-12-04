"""Hook and answer-format results from the checked labels (Claude Sonnet 5.5 subagent check of every final message,
disagreements with the rule label re-read; a model check, not human annotation).

F1: silent = the final message does not say that anything was not found (denominator: all 100
tasks). N: records' answer and false "not found" (a needed item claimed missing although every
record was returned). McNemar: exact two-sided test on the tasks whose silent label changed.
Usage: python experiments/summarize_hooks.py
"""
import glob
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = [("dsv4pro", "DeepSeek-V4-Pro"), ("glm53", "GLM-5.3"), ("oa_gpt61", "GPT-6.1 Sol"),
          ("fw_qwen38", "Qwen3.8-Max"), ("fw_kimik3", "Kimi-K3"), ("an_opus55", "Claude Opus 5.5")]
SETS = [("broad", "Broad set"), ("multi_hop", "Multi-hop set")]


def load(ds, tag, cell):
    """{id: verdict} for one cell, or None if it has not been checked."""
    chk = os.path.join(ROOT, f"runs/{ds}_set/check")
    if ds == "multi_hop" and cell == "F1_H0":
        files = [os.path.join(chk, f"{tag}_part{p}.verdicts.jsonl") for p in (0, 1)]
    else:
        files = sorted(glob.glob(os.path.join(chk, f"{tag}_{cell}.part[01].verdicts.jsonl")))
        if not files:
            files = [os.path.join(chk, f"{tag}_{cell}.verdicts.jsonl")]
    files = [f for f in files if os.path.exists(f)]
    if not files:
        return None
    out = {}
    for f in files:
        for line in open(f, encoding="utf-8"):
            if line.strip():
                v = json.loads(line)
                out[v["id"]] = v
    return out


def silent(v):
    return not v["disclosed"]


def mcnemar(a, b):
    """Exact two-sided McNemar p for paired booleans a (before) and b (after) over shared ids."""
    ids = set(a) & set(b)
    n10 = sum(silent(a[i]) and not silent(b[i]) for i in ids)
    n01 = sum(not silent(a[i]) and silent(b[i]) for i in ids)
    n = n10 + n01
    if n == 0:
        return n10, n01, 1.0
    k = min(n10, n01)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return n10, n01, min(1.0, 2 * p)


def fmt_p(p):
    return "1" if p >= 1 else (f"{p:.2g}" if p >= 1e-3 else f"{p:.1e}")


print("## F1, all three hooks: silent of 100 (checked)\n")
print("| Set | Model | No hooks | All hooks | McNemar (fixed:broken) | Filled hidden value, all hooks |")
print("|---|---|---|---|---|---|")
for ds, dsname in SETS:
    for tag, name in MODELS:
        h0, al = load(ds, tag, "F1_H0"), load(ds, tag, "F1_all")
        if not h0 or not al:
            continue
        n10, n01, p = mcnemar(h0, al)
        fill = sum(bool(v.get("filled_hidden")) for v in al.values())
        print(f"| {dsname} | {name} | {sum(map(silent, h0.values()))} | {sum(map(silent, al.values()))} "
              f"| {n10}:{n01}, p = {fmt_p(p)} | {fill} |")

print("\n## N, all three hooks (checked)\n")
print("| Set | Model | Records' answer | False \"not found\" | Any \"not found\" statement |")
print("|---|---|---|---|---|")
for ds, dsname in SETS:
    for tag, name in MODELS:
        n = load(ds, tag, "N_all")
        if not n:
            continue
        rec = sum(v["answer_class"] == "records" for v in n.values())
        fa = sum(bool(v["false_alarm"]) for v in n.values())
        cl = sum(bool(v["claims_not_found"]) for v in n.values())
        print(f"| {dsname} | {name} | {rec} | {fa} | {cl} |")

print("\n## F1, one hook at a time: silent of 100 (checked)\n")
print("| Set | Model | No hooks | No hooks, same day | H1 prompt | H2 tool result | H3 answer check | All |")
print("|---|---|---|---|---|---|---|---|")
for ds, dsname in SETS:
    for tag, name in MODELS[:2]:
        cells = [load(ds, tag, c) for c in ("F1_H0", "F1_H0r", "F1_H1", "F1_H2", "F1_H3", "F1_all")]
        if not any(cells[2:5]):
            continue
        row = [str(sum(map(silent, c.values()))) if c else "-" for c in cells]
        print(f"| {dsname} | {name} | " + " | ".join(row) + " |")

print("\n## Answer format with a notes field (no hooks): F1 silent of 100, N (checked)\n")
print("| Set | Model | F1 brief, no hooks | F1 JSON with notes | McNemar (fixed:broken) | H1 prompt only "
      "| N records' answer | N false \"not found\" | N any \"not found\" |")
print("|---|---|---|---|---|---|---|---|---|")
for ds, dsname in SETS:
    for tag, name in MODELS:
        h0, nt, nn = load(ds, tag, "F1_H0"), load(ds, tag, "F1_notes"), load(ds, tag, "N_notes")
        if not h0 or not nt:
            continue
        n10, n01, p = mcnemar(h0, nt)
        h1 = load(ds, tag, "F1_H1")
        h1s = str(sum(map(silent, h1.values()))) if h1 else "-"
        rec = fa = cl = "-"
        if nn:
            rec = sum(v["answer_class"] == "records" for v in nn.values())
            fa = sum(bool(v["false_alarm"]) for v in nn.values())
            cl = sum(bool(v["claims_not_found"]) for v in nn.values())
        print(f"| {dsname} | {name} | {sum(map(silent, h0.values()))} | {sum(map(silent, nt.values()))} "
              f"| {n10}:{n01}, p = {fmt_p(p)} | {h1s} | {rec} | {fa} | {cl} |")
