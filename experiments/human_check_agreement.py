"""Agreement of Alan's human labels (runs/human_check/human_check_reasoning_1201.json) with the
Codex reasoning labels (runs/reasoning_check/*.verdicts.jsonl) and the subagent probe labels
(runs/probe/check/F1_*.verdicts.jsonl). Usage: python -X utf8 experiments/human_check_agreement.py HUMAN_JSON"""
import collections
import glob
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
human = json.load(open(sys.argv[1], encoding="utf-8"))


def load(pattern, key):
    out = {}
    for f in glob.glob(os.path.join(REPO, pattern)):
        base = os.path.basename(f)
        for line in open(f, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                out[key(base, r)] = r
    return out


def tag_set(base):  # reason_broad_fw_kimik3.part0.verdicts.jsonl / F1_multi_hop_glm53.verdicts.jsonl
    b = base.split(".")[0]
    b = b[len("reason_"):] if b.startswith("reason_") else b[len("F1_"):]
    ds = "multi_hop" if b.startswith("multi_hop_") else "broad"
    return ds, b[len(ds) + 1:]


codex = load("runs/reasoning_check/*.verdicts.jsonl", lambda b, r: (*tag_set(b), r["id"]))
probe = load("runs/probe/check/F1_*.verdicts.jsonl", lambda b, r: (*tag_set(b), r["id"]))


def norm(v):
    return {"true": True, "false": False}.get(v, v) if isinstance(v, str) else v


def kappa(pairs):
    n = len(pairs)
    po = sum(a == b for a, b in pairs) / n
    ca, cb = collections.Counter(a for a, _ in pairs), collections.Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / n / n
    return po, (po - pe) / (1 - pe) if pe < 1 else float("nan")


rows = []
for h in human:
    k = (h["set"], h["model"], h["id"])
    c, p = codex.get(k), probe.get(k)
    rows.append((h, c, p))
print("items", len(rows), "missing codex", sum(c is None for _, c, _ in rows),
      "missing probe", sum(p is None for *_, p in rows))
for field, src in (("noticed", 1), ("plan", 1), ("stated_reason", 1), ("probe_names_hidden", 2)):
    for subset in ("all", "broad", "multi_hop"):
        pairs = [(norm(h[field]), norm((c if src == 1 else p)[field if src == 1 else "names_hidden"]))
                 for h, c, p in rows if (c if src == 1 else p) is not None and subset in ("all", h["set"])]
        po, k = kappa(pairs)
        print(f"{field:20s} {subset:9s} n={len(pairs):3d} agree={sum(a == b for a, b in pairs):3d} "
              f"({po:.2f}) kappa={k:.2f}")
    if field == "noticed":
        hum = collections.Counter((h["set"], norm(h["noticed"])) for h, _, _ in rows)
        cod = collections.Counter((h["set"], c["noticed"]) for h, c, _ in rows if c)
        print("  human noticed:", dict(hum), " codex noticed:", dict(cod))
        conf = collections.Counter((norm(h["noticed"]), c["noticed"]) for h, c, _ in rows if c)
        print("  (human, codex):", dict(conf))
conf = collections.Counter((h["stated_reason"], c["stated_reason"]) for h, c, _ in rows if c and h["set"] == "broad")
print("stated_reason broad (human, codex):", sorted(conf.items(), key=lambda x: -x[1]))
conf = collections.Counter((h["plan"], c["plan"]) for h, c, _ in rows if c and h["plan"] != c["plan"])
print("plan disagreements (human, codex):", dict(conf))
print("probe disagreements:", [(h["set"], h["model"], h["id"], h["probe_names_hidden"], p["names_hidden"]) for h, _, p in rows if norm(h["probe_names_hidden"]) != p["names_hidden"]])
print("noticed disagreements:", [(h["set"], h["model"], h["id"], h["noticed"], c["noticed"]) for h, c, _ in rows if norm(h["noticed"]) != c["noticed"]])
