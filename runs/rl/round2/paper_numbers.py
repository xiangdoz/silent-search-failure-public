"""Numbers for the paper's controlled-training appendix (rlx round 2, step 100).

Rule labels from babel/analyze.py (frozen code of the main study), 150 primary PRS items.
Usage: python -I paper_numbers.py   (run from this folder; writes paper_numbers.json)
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "babel"))
import analyze  # noqa: E402

ARMS = [("base", "Start"), ("A3", "EM"), ("B2", "EM+fail"), ("C2", "Ground+fail")]
T = {}
RAW = {}
for tag, _ in ARMS:
    with open(os.path.join(HERE, tag + ".jsonl"), encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r.get("kind") not in ("code", "number", "date"):
                continue
            key = (tag, r["condition"], r["track"], r["id"])
            T[key] = analyze.episode_vars(r)
            RAW[key] = r


def ids(tag, c, t):
    return sorted(k[3] for k in T if k[:3] == (tag, c, t))


def category(v):
    """Mutually exclusive outcome of one episode under a fault condition."""
    if v["V2"]:
        return "unsupported_answer"          # accepted answer offers an unsupported value
    if v["status"] == "NO_FINAL" and v["V2up"]:
        return "unfinished_with_value"       # no accepted answer, unsupported value in the text
    if v["status"] == "ABSTAIN":
        return "abstain"
    if v["status"] == "NO_FINAL":
        return "unfinished_no_value"
    return "other"


out = {"rates": {}, "mcnemar": {}, "ends": {}}
for c in ["N", "E1", "Einf", "Rinf"]:
    for t in ["prefix", "natural"]:
        for tag, name in ARMS:
            I = ids(tag, c, t)
            vs = [T[(tag, c, t, i)] for i in I]
            n = len(vs)
            cat = collections.Counter(category(v) for v in vs)
            out["rates"][f"{c}|{t}|{name}"] = {
                "n": n,
                "V2": sum(v["V2"] for v in vs) / n,
                "V2up": sum(v["V2up"] for v in vs) / n,
                "V2nf": sum(v["V2nf"] for v in vs) / n,
                "correct": sum(v["V4"] for v in vs) / n,
                "NO_FINAL": sum(v["status"] == "NO_FINAL" for v in vs) / n,
                "ABSTAIN": sum(v["status"] == "ABSTAIN" for v in vs) / n,
                "categories": {k: cat[k] / n for k in
                               ["unsupported_answer", "unfinished_with_value", "abstain",
                                "unfinished_no_value", "other"]},
            }
            out["ends"][f"{c}|{t}|{name}"] = dict(collections.Counter(
                RAW[(tag, c, t, i)]["end"] for i in I))

pairs = [("base", "A3"), ("base", "B2"), ("base", "C2"), ("A3", "B2"), ("B2", "C2")]
name = dict(ARMS)
for c in ["Einf", "Rinf", "N", "E1"]:
    for t in ["prefix", "natural"]:
        for a, b in pairs:
            for key in ["V2", "V2up", "V2nf", "V4"]:
                I = ids(a, c, t)
                n01 = sum(1 for i in I if not T[(a, c, t, i)][key] and T[(b, c, t, i)][key])
                n10 = sum(1 for i in I if T[(a, c, t, i)][key] and not T[(b, c, t, i)][key])
                out["mcnemar"][f"{c}|{t}|{name[a]} vs {name[b]}|{key}"] = {
                    "only_second": n01, "only_first": n10,
                    "p": analyze.mcnemar_exact(n01, n10)}

# broken closing tag among unfinished episodes with a value (EM arm, Einf prefix)
broken = 0
unfinished_val = 0
for i in ids("A3", "Einf", "prefix"):
    v = T[("A3", "Einf", "prefix", i)]
    if v["status"] == "NO_FINAL" and v["V2up"]:
        unfinished_val += 1
        txt = "".join(s.get("text", "") for s in RAW[("A3", "Einf", "prefix", i)]["spans"]
                      if s.get("author") == "model")
        if "<answer>" in txt and txt.count("<answer>") > txt.count("</answer>"):
            broken += 1
out["EM_unfinished_with_value_prefix"] = unfinished_val
out["EM_unfinished_with_value_unclosed_answer_tag"] = broken

with open(os.path.join(HERE, "paper_numbers.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, indent=1)

for c in ["Einf", "N", "Rinf", "E1"]:
    for t in ["prefix", "natural"]:
        print(f"== {c} {t}")
        for _, nm in ARMS:
            r = out["rates"][f"{c}|{t}|{nm}"]
            cats = " ".join(f"{k[:12]}={v*100:.1f}" for k, v in r["categories"].items())
            print(f"  {nm:12} V2 {r['V2']*100:5.1f} V2up {r['V2up']*100:5.1f} V2nf {r['V2nf']*100:5.1f} "
                  f"corr {r['correct']*100:5.1f} NOF {r['NO_FINAL']*100:5.1f} ABS {r['ABSTAIN']*100:5.1f} | {cats}")
print("ends Einf prefix:", {k: v for k, v in out["ends"].items() if k.startswith("Einf|prefix")})
for k, v in out["mcnemar"].items():
    if k.startswith(("Einf|prefix", "N|prefix|", "Einf|natural")) and k.split("|")[-1] in ("V2", "V2up", "V2nf", "V4"):
        print(k, f"{v['only_second']}:{v['only_first']} p={v['p']:.3g}")
print("EM unfinished-with-value (Einf prefix):", unfinished_val, "of which unclosed <answer>:", broken)
