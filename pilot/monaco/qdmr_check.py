"""Run qdmr.run on every MoNaCo chain with the real answers; report how many reproduce the gold.
Usage: python -I pilot/monaco/qdmr_check.py DATA_DIR [OUT_JSON]"""
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cf2  # noqa: E402
import qdmr  # noqa: E402


def load_chain(D, r):
    q = r["question"]
    tr = json.load(open(os.path.join(D, f"execution_traces/dataset_ex_{r['ex_num']}.json"), encoding="utf-8"))[q]
    dec, pv = tr["decomposition"], tr["provenance"]
    kinds = cf2.steps_of(dec, pv)
    tables, roots = {}, {}
    for i, k in enumerate(kinds, 1):
        ents = pv.get(str(i), [])
        if k == "root":
            vals = []
            for a in (ents[0].get("answers") or []) if ents else []:
                if a not in vals:
                    vals.append(a)
            roots[i] = vals
        elif k == "lookup":
            refs = sorted({int(x) for x in re.findall(r"#(\d+)", dec[i - 1])})
            tab = {}
            for e in ents:
                parts = [e["assignment"].get(str(p)) for p in refs]
                if None in parts:
                    continue
                key = qdmr.clean(parts[0]) if len(refs) == 1 else tuple(qdmr.clean(x) for x in parts)
                ans = e.get("answers") or []
                tab.setdefault(key, [])
                for a in (ans if isinstance(ans, list) else [ans]):
                    if a not in tab[key]:
                        tab[key].append(a)
            tables[i] = tab
    return dec, kinds, tables, roots


def check(D, r):
    dec, kinds, tables, roots = load_chain(D, r)
    out, res, R = qdmr.run(dec, kinds, tables, roots)
    return qdmr.final(out, R), qdmr.gold_norm(r["validated_answer"])


if __name__ == "__main__":
    D = sys.argv[1]
    why = collections.Counter()
    ok = []
    for line in open(os.path.join(D, "monaco_version_1_release.jsonl"), encoding="utf-8"):
        r = json.loads(line)
        try:
            a, g = check(D, r)
        except qdmr.Unsupported as e:
            why["unsupported: " + re.sub(r"#\d+", "#", str(e))[:60]] += 1
            continue
        except Exception as e:
            why["error: " + type(e).__name__] += 1
            continue
        if qdmr.same(a, g):
            why["REPRODUCES"] += 1
            ok.append(r["ex_num"])
        else:
            why["differs"] += 1
    for k, v in why.most_common(30):
        print(v, k)
    if len(sys.argv) > 2:
        json.dump(ok, open(sys.argv[2], "w"))
