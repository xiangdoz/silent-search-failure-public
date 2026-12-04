"""Counterfactual MoNaCo tasks, wider pool (2026-11-17).

cf.py needs the shape list -> one lookup -> operators. Here any chain qualifies if its LAST
lookup step L asks one question about each element of one earlier step r ("... #r ..."), and the
operator steps after L, renumbered r -> #1, L -> #2, are a pattern cf.classify can execute. Steps
before L keep MoNaCo's recorded answers (they are not edited, so they need no execution); only
L's values are changed (cf.make_variants: reassign / scale), and the hidden record is one of L's.

Searchable documents: one record per element of r with its edited L value, plus one document per
answer of every earlier non-operator step (real values, MoNaCo evidence), so the model can do
the earlier steps itself.

Check: the operator steps run on the REAL values of L must give MoNaCo's validated answer;
questions where they do not are dropped (this checks the parsing and the executor per question).
Usage: python -I pilot/monaco/cf2.py DATA_DIR OUT_JSONL [--variants 3] [--max-list 30]"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402
import cf  # noqa: E402


def norm_gold(gold):
    flat = gold[0] if (len(gold) == 1 and isinstance(gold[0], list)) else gold
    out = []
    for g in flat:
        if isinstance(g, (int, float)) and not isinstance(g, bool):
            out.append(float(g))
        else:
            out.append(build.clean(g).lower())
    return out


def same_answer(ans, gold):
    g = norm_gold(gold)
    if isinstance(ans, (int, float)):
        return len(g) == 1 and isinstance(g[0], float) and abs(g[0] - ans) <= max(abs(ans) * 0.005, 0.01)
    a = [x.lower() for x in (ans if isinstance(ans, tuple) else (ans,))]
    return len(g) == len(a) and set(g) == set(a)


def steps_of(dec, pv):
    kinds = []
    for i, s in enumerate(dec, 1):
        ents = pv.get(str(i), [])
        disc = bool(ents and ents[0].get("discrete_step"))
        kinds.append("op" if disc else ("lookup" if re.search(r"#\d+", s) else "root"))
    return kinds


def candidates(data_dir, max_list):
    td = json.load(open(os.path.join(data_dir, "time_dependency_data/monaco_time_dependent_questions.json"),
                        encoding="utf-8"))
    for line in open(os.path.join(data_dir, "monaco_version_1_release.jsonl"), encoding="utf-8"):
        r = json.loads(line)
        q = r["question"]
        tr = json.load(open(os.path.join(data_dir, f"execution_traces/dataset_ex_{r['ex_num']}.json"),
                            encoding="utf-8"))[q]
        dec, pv = tr["decomposition"], tr["provenance"]
        kinds = steps_of(dec, pv)
        looks = [i for i, k in enumerate(kinds, 1) if k != "op"]
        if len(looks) < 2:
            yield r["ex_num"], "no_lookup", None
            continue
        L = looks[-1]
        refs = sorted({int(x) for x in re.findall(r"#(\d+)", dec[L - 1])})
        if kinds[L - 1] != "lookup" or len(refs) != 1:
            yield r["ex_num"], "last_lookup_not_on_one_step", None
            continue
        rr = refs[0]
        ops = dec[L:]
        if not ops:
            yield r["ex_num"], "no_ops_after_lookup", None
            continue
        # renumber: r -> 1, L -> 2, op steps L+1.. -> 3..; any other reference -> unsupported
        mp = {rr: 1, L: 2}
        for j in range(L + 1, len(dec) + 1):
            mp[j] = j - L + 2
        bad = False

        def ren(m):
            nonlocal bad
            k = int(m.group(1))
            if k not in mp:
                bad = True
                return m.group(0)
            return f"#{mp[k]}"
        ops2 = [re.sub(r"#(\d+)", ren, o) for o in ops]
        if bad:
            yield r["ex_num"], "ops_use_other_steps", None
            continue
        spec = cf.classify(["list", "lookup"] + ops2, 1)
        if spec is None:
            yield r["ex_num"], "ops_not_supported", None
            continue
        ents = pv[str(L)]
        if any((e.get("answer_in_wiki") or ["no"])[0] != "yes" or not e.get("answers") for e in ents):
            yield r["ex_num"], "lookup_not_in_wiki", None
            continue
        by = {}
        for e in ents:
            by.setdefault(build.clean(e["assignment"].get(str(rr))), []).append(e)
        if any(len(v) != 1 for v in by.values()) or not 3 <= len(by) <= max_list:
            yield r["ex_num"], "items_not_one_each_or_size", None
            continue
        names = list(by)
        # earlier non-operator steps: documents with real values
        ctx = []
        for i, k in enumerate(kinds[:L - 1], 1):
            if k == "op":
                continue
            for e in pv.get(str(i), []):
                d = build.item_doc(e, ", ".join(build.clean(a) for a in e.get("answers") or []) or "?")
                ctx.append({"title": d["title"], "text": f"{e['subquestion']} {', '.join(str(a) for a in e.get('answers') or [])}."
                            if d["text"].startswith("?") else d["text"]})
        task = {"id": f"monaco_{r['ex_num']}", "mode": "multi", "format": "derive", "question": q,
                "names": names, "k": len(names), "list_items": names,
                "sub_questions": [by[n][0]["subquestion"] for n in names],
                "golden": [[", ".join(str(a) for a in by[n][0]["answers"])] for n in names],
                "gold_final": r["validated_answer"], "decomposition": ["list", "lookup"] + ops2,
                "decomposition_orig": dec, "edited_step": L,
                "records": [{"title": build.page_title((by[n][0].get("source_url") or [""])[0]) or n, "text": ""}
                            for n in names],
                "distractors": ctx, "budget": len(names) + 3 + min(len(ctx), 10),
                "source_ids": [r["ex_num"]], "time_dependent": td.get(q, {}).get("is_time_dependent")}
        yield r["ex_num"], "candidate", (task, spec)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir")
    ap.add_argument("out")
    ap.add_argument("--variants", type=int, default=3)
    ap.add_argument("--seed", type=int, default=20261117)
    ap.add_argument("--max-list", type=int, default=30)
    ap.add_argument("--types", default="argext,kth,thresh,agg")
    ap.add_argument("--flippable", help="JSON {question id: [flippable item names]} from the "
                                        "per-question check; yes/no questions not in it are dropped")
    ap.add_argument("--list-candidates", help="write the pre-variant candidates (for the check) here")
    a = ap.parse_args()
    flip = json.load(open(a.flippable, encoding="utf-8")) if a.flippable else None
    cand_out = open(a.list_candidates, "w", encoding="utf-8", newline="\n") if a.list_candidates else None
    why, res, qs = {}, [], 0
    for ex, w, x in candidates(a.data_dir, a.max_list):
        if x is not None:
            task, spec = x
            if cand_out:
                cand_out.write(json.dumps(dict(task, spec=spec), ensure_ascii=False) + "\n")
            if spec["type"] == "yesno" and flip is not None:
                if task["id"] not in flip:
                    why["yesno_not_checked_or_rejected"] = why.get("yesno_not_checked_or_rejected", 0) + 1
                    continue
                task["flippable"] = [i for i, n in enumerate(task["names"]) if n in set(flip[task["id"]])]
            vs, w2 = cf.make_variants(task, a.variants, a.seed, tuple(a.types.split(",")))
            if w2 == "ok":
                # the executor on the real values must reproduce MoNaCo's answer
                if not same_answer(vs[0]["real_answer"], task["gold_final"]):
                    w = "executor_disagrees_with_gold"
                else:
                    w = "ok"
                    qs += 1
                    res += vs
            else:
                w = w2
        why[w] = why.get(w, 0) + 1
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        for t in res:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    print(f"{len(res)} variants from {qs} questions -> {a.out}")
    print(dict(sorted(why.items(), key=lambda x: -x[1])))
