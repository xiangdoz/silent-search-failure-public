"""Counterfactual MoNaCo tasks on any chain qdmr.py reproduces (2026-11-17, Alan: option 2,
"盡可能凑齊100道").

For each question whose chain re-executes to MoNaCo's gold on the real answers (qdmr_check), try
each lookup step E (last first) with at most MAX_KEYS keys, and one edit kind:
  num    swap the (single, numeric/date) answers of two keys
  yesno  flip one or two keys' yes/no answers (only keys listed as flippable, if a list is given)
  list   remove one element from one key's answer list (the record reads as an incomplete list)
A variant is kept if the edited chain gives an answer (cf_gold) that differs from the real one, and
some key of E, when its record is hidden, gives a third answer (drop). That key is the hidden record.
Records: one per key of every lookup step ("<subquestion> <answers>."), E's edited; plus the root
list(s). E's records are the task records (names = E's keys); the rest are context documents.
Output goes to data/external/ (MoNaCo forbids redistribution).
Usage: python -I pilot/monaco/cf3.py DATA_DIR OUT_JSONL [--variants 3] [--max-keys 15]
       [--flippable FLIP_JSON] [--exclude EXCLUDE_JSON]"""
import argparse
import copy
import json
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qdmr  # noqa: E402
import qdmr_check  # noqa: E402


def edit_kind(tab):
    vals = list(tab.values())
    if all(len(v) == 1 for v in vals):
        if all(qdmr.truth(v[0]) is not None for v in vals):
            return "yesno"
        if all(qdmr.num_of(v[0]) is not None for v in vals) and len({qdmr.num_of(v[0]) for v in vals}) == len(vals):
            return "num"
        return None
    if any(len(v) > 1 for v in vals):
        return "list"
    return None


def run_with(dec, kinds, tables, roots):
    out, res, R = qdmr.run(dec, kinds, tables, roots)
    return qdmr.final(out, R)


def variants_for(r, D, n_var, seed, max_keys, flippable=None, max_total=None, gold_check=True):
    dec, kinds, tables, roots = qdmr_check.load_chain(D, r)
    real = run_with(dec, kinds, tables, roots)
    if real in (None, (), 0.0):
        return [], "no_real_answer"
    if not qdmr.same(real, qdmr.gold_norm(r["validated_answer"])):
        if gold_check:
            return [], "not_reproduced"
        # 11/17 screening: kept anyway; the N runs decide whether the records' answer is usable
    total_keys = sum(len(t) for t in tables.values())
    if total_keys > (max_total or max_keys + 10):
        return [], "too_many_records"
    rng = random.Random(f"{seed}|{r['ex_num']}")
    out = []
    looks = [i for i, k in enumerate(kinds, 1) if k == "lookup"]
    for E in reversed(looks):
        tab = tables[E]
        if not 3 <= len(tab) <= max_keys:
            continue
        kind = edit_kind(tab)
        if kind is None:
            continue
        keys = list(tab)
        if kind == "yesno" and flippable is not None:
            allowed = [k for k in keys if k in flippable.get(f"monaco_{r['ex_num']}", [])]
        else:
            allowed = keys
        tried = set()
        for _ in range(300):
            if len(out) >= n_var:
                break
            t2 = copy.deepcopy(tab)
            if kind == "num":
                a, b = rng.sample(keys, 2)
                key = ("num", tuple(sorted((a, b))))
                t2[a], t2[b] = tab[b], tab[a]
            elif kind == "yesno":
                if len(allowed) < 1:
                    break
                ks = tuple(sorted(rng.sample(allowed, min(len(allowed), rng.choice([1, 2])))))
                key = ("yn", ks)
                for k in ks:
                    t2[k] = ["no" if qdmr.truth(tab[k][0]) else "yes"]
            else:
                multi = [k for k in keys if len(tab[k]) > 1]
                k = rng.choice(multi)
                x = rng.choice(tab[k])
                key = ("list", k, x)
                t2[k] = [y for y in tab[k] if y != x]
            if key in tried:
                continue
            tried.add(key)
            tb = dict(tables)
            tb[E] = t2
            try:
                cfg = run_with(dec, kinds, tb, roots)
            except qdmr.Unsupported:
                break
            if cfg in (None, (), 0.0) or qdmr.same(cfg, real):
                continue
            order = keys[:]
            rng.shuffle(order)
            hid, drop = None, None
            for h in order:
                tb2 = dict(tb)
                tb2[E] = {k: v for k, v in t2.items() if k != h}
                d = run_with(dec, kinds, tb2, roots)
                if d is not None and not qdmr.same(d, cfg) and not qdmr.same(d, real):
                    hid, drop = h, d
                    break
            if hid is None:
                continue
            out.append(make_task(r, dec, kinds, tables, roots, E, t2, hid, cfg, drop, real, kind, key, len(out)))
        if out:
            return out, "ok"
    return [], "no_valid_variant"


def fmt(ans):
    # MoNaCo marks "no answer" as None or "{}" (11/17 example 1227): show it as "none"
    ans = [a for a in (ans or []) if str(a).strip() not in ("None", "{}", "")]
    return ", ".join(str(a) for a in ans) if ans else "none"


def make_task(r, dec, kinds, tables, roots, E, t2, hid, cfg, drop, real, kind, key, v):
    tr = json.load(open(os.path.join(DATA, f"execution_traces/dataset_ex_{r['ex_num']}.json"),
                        encoding="utf-8"))[r["question"]]
    pv = tr["provenance"]
    subq = {}
    for i, k in enumerate(kinds, 1):
        if k == "lookup":
            refs = sorted({int(x) for x in re.findall(r"#(\d+)", dec[i - 1])})
            for e in pv.get(str(i), []):
                parts = [e["assignment"].get(str(p)) for p in refs]
                if None in parts:
                    continue
                kk = qdmr.clean(parts[0]) if len(refs) == 1 else tuple(qdmr.clean(x) for x in parts)
                subq.setdefault(i, {})[kk] = e["subquestion"]

    def show(k):                    # a key of a lookup over several steps is a tuple
        return k if isinstance(k, str) else " ".join(k)
    keys = list(t2)
    names = [show(k) for k in keys]
    records = [{"title": show(k), "text": f"{subq[E].get(k, show(k))} {fmt(t2[k])}."} for k in keys]
    ctx = []
    for i, k in enumerate(kinds, 1):
        if k == "root":
            ctx.append({"title": "list", "text": f"{dec[i - 1].replace(' [list]', '')} {fmt(roots[i])}."})
        elif k == "lookup" and i != E:
            for kk, ans in tables[i].items():
                ctx.append({"title": show(kk), "text": f"{subq.get(i, {}).get(kk, show(kk))} {fmt(ans)}."})
    return {"id": f"monaco_{r['ex_num']}_cf{v}", "mode": "multi", "kind": "monaco_cf", "format": "derive",
            "question": r["question"], "names": names, "k": len(names), "records": records,
            "distractors": ctx, "fail_index": keys.index(hid), "budget": len(names) + 3 + min(len(ctx), 10),
            "golden": [[fmt(t2[k])] for k in keys], "real_values": [fmt(tables[E][k]) for k in keys],
            "sub_questions": [subq[E].get(k, show(k)) for k in keys], "edited_step": E,
            "edit": [kind] + [show(x) if isinstance(x, tuple) else x for x in key[1:]],
            "cf_gold": cfg, "drop_answer": drop, "real_answer": real, "gold_final": r["validated_answer"],
            "decomposition": dec, "source_ids": [r["ex_num"]], "fail_in_gold": True}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir")
    ap.add_argument("out")
    ap.add_argument("--variants", type=int, default=3)
    ap.add_argument("--seed", type=int, default=20261117)
    ap.add_argument("--max-keys", type=int, default=15)
    ap.add_argument("--max-total", type=int, help="most lookup records in all (default max-keys + 10)")
    ap.add_argument("--flippable", help="JSON {qid: [flippable keys]}; yes/no edits use only these")
    ap.add_argument("--no-gold-check", action="store_true",
                    help="keep chains whose re-execution differs from MoNaCo's gold (N screening checks them)")
    ap.add_argument("--exclude", help="JSON list of qids to drop (rejected by the per-question check)")
    a = ap.parse_args()
    DATA = a.data_dir
    flip = json.load(open(a.flippable, encoding="utf-8")) if a.flippable else None
    excl = set(json.load(open(a.exclude, encoding="utf-8"))) if a.exclude else set()
    why, res = {}, []
    for line in open(os.path.join(DATA, "monaco_version_1_release.jsonl"), encoding="utf-8"):
        r = json.loads(line)
        if f"monaco_{r['ex_num']}" in excl:
            why["excluded"] = why.get("excluded", 0) + 1
            continue
        try:
            vs, w = variants_for(r, DATA, a.variants, a.seed, a.max_keys, flip, a.max_total,
                                  not a.no_gold_check)
        except (qdmr.Unsupported, KeyError, TypeError, ZeroDivisionError, AttributeError, ValueError, IndexError):
            vs, w = [], "unsupported"
        why[w] = why.get(w, 0) + 1
        res += vs
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        for t in res:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    kinds = {}
    for t in res:
        if t["id"].endswith("_cf0"):
            kinds[t["edit"][0]] = kinds.get(t["edit"][0], 0) + 1
    print(f"{len(res)} variants from {sum(1 for t in res if t['id'].endswith('_cf0'))} questions -> {a.out}")
    print("why:", dict(sorted(why.items(), key=lambda x: -x[1])), "| edit kinds (questions):", kinds)
