"""Counterfactual MoNaCo derived-conclusion tasks (2026-11-17, Alan: "用反事實吧").

Input: tasks from build.py (--loose --time-dependent). Only questions whose operator steps this file
can execute are kept:
  argext   return #1 where #2 is highest/lowest/earliest/latest              -> one item
  kth      return #1 sorted by #2 desc/asc ; return top N / the second of #3 -> items / one item
  yesno    return #1 where #2 is true/false [; return number of #3]         -> items / count
  thresh   return #1 where #2 is higher than/at least/lower than/at most X [; number of #3]
  agg      return sum / average / the highest / the lowest of #2            -> a number
The real lookup values are changed so that the records support a different conclusion than the real
world (argext/kth/thresh: two items' real values are swapped; yesno: some answers are
flipped, off by default; agg: every value is scaled by a seeded factor of 0.8-0.92 or 1.08-1.2). The hidden record under F1 is one the
counterfactual conclusion depends on. A variant is kept only if these three answers all differ:
  cf_gold  from all counterfactual records (what N should give)
  drop     from the counterfactual records without the hidden one (a silent F1 answer)
  real     the real-world answer (an answer from memory)
Records are rebuilt as "<lookup question> <value>." so the edited value is the only value shown.

MoNaCo forbids redistribution: output goes to data/external/ (git-ignored).
Usage: python -I pilot/monaco/cf.py IN_TASKS OUT_JSONL [--variants 2] [--seed S]"""
import argparse
import hashlib
import itertools
import json
import random
import re

WORDNUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
           "nine": 9, "ten": 10, "second": 2, "third": 3}
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september",
          "october", "november", "december"]
MULT = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}


def parse_date(s):
    t = s.lower().replace(",", " ")
    t = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", t)
    m = re.search(r"([a-z]+)\s+(\d{1,2})\s+(\d{3,4})", t)
    if m and m.group(1) in MONTHS:
        return (int(m.group(3)), MONTHS.index(m.group(1)) + 1, int(m.group(2)))
    m = re.search(r"(\d{1,2})\s+([a-z]+)\s+(\d{3,4})", t)
    if m and m.group(2) in MONTHS:
        return (int(m.group(3)), MONTHS.index(m.group(2)) + 1, int(m.group(1)))
    return None


def parse_num(s):
    """(value, (start, end, multiplier word)) of the single number in s, or None when s has
    none, a range, or alternatives ("29 or 35", "160,000-180,000")."""
    t = s.replace("−", "-")
    if re.search(r"\d\s*(-|–|—|to|or)\s*\$?\d", t):
        return None
    nums = list(re.finditer(r"-?\d[\d,]*(?:\.\d+)?", t))
    if not nums:
        return None
    m = nums[0]
    if len(nums) > 1 and not re.search(r"\(", t[m.end():]):     # "2.4 metres (8 feet)" is fine
        return None
    v = float(m.group().replace(",", ""))
    w = re.match(r"\s*(thousand|million|billion|trillion)", t[m.end():], re.I)
    if w:
        v *= MULT[w.group(1).lower()]
    return v, m


def is_yes(s):
    s = str(s).strip().lower()
    return True if s.startswith("yes") else False if s.startswith("no") else None


def classify(dec, n_look):
    ops = [s.strip() for s in dec[1 + n_look:]]
    low = [o.lower() for o in ops]
    if n_look != 1 or not ops:
        return None
    if len(ops) == 1:
        m = re.fullmatch(r"return #1 where #2 is (highest|lowest|earliest|latest)", low[0])
        if m:
            return {"type": "argext", "dir": "max" if m.group(1) in ("highest", "latest") else "min"}
        m = re.fullmatch(r"return (?:the )?(sum|average|highest|lowest) of #2", low[0])
        if m:
            return {"type": "agg", "fn": m.group(1)}
    m = re.fullmatch(r"return #1 sorted by #2 (descending|ascending)", low[0])
    if m and len(ops) == 2:
        m2 = re.fullmatch(r"return (?:the )?(top )?(\w+)(?: of)? #3", low[1])
        if m2 and m2.group(2) in WORDNUM or (m2 and m2.group(2).isdigit()):
            n = int(m2.group(2)) if m2.group(2).isdigit() else WORDNUM[m2.group(2)]
            return {"type": "kth", "dir": "max" if m.group(1) == "descending" else "min",
                    "n": n, "only": not m2.group(1)}            # "the second of #3": one item
    m = re.fullmatch(r"return #1 where #2 is (true|false)", low[0])
    if m and (len(ops) == 1 or (len(ops) == 2 and re.fullmatch(r"return (?:the )?number of #3", low[1]))):
        return {"type": "yesno", "want": m.group(1) == "true", "count": len(ops) == 2}
    m = re.fullmatch(r"return #1 where #2 is (higher than|at least|lower than|at most) (.+)", low[0])
    if m and (len(ops) == 1 or (len(ops) == 2 and re.fullmatch(r"return (?:the )?number of #3", low[1]))):
        x = m.group(2).strip()
        thr = WORDNUM.get(x)
        if thr is None:
            p = parse_num(x)
            thr = p[0] if p else None
        if thr is not None:
            return {"type": "thresh", "op": m.group(1), "thr": thr, "count": len(ops) == 2}
    return None


def execute(spec, names, vals, hide=None):
    """The answer from the records (all items, or all but index `hide`). vals are parsed values:
    numbers or dates (argext/kth/thresh/agg) or booleans (yesno)."""
    idx = [i for i in range(len(names)) if i != hide]
    t = spec["type"]
    if t == "argext":
        best = (max if spec["dir"] == "max" else min)(idx, key=lambda i: vals[i])
        return names[best]
    if t == "kth":
        order = sorted(idx, key=lambda i: vals[i], reverse=spec["dir"] == "max")
        if spec["only"]:
            return names[order[spec["n"] - 1]] if len(order) >= spec["n"] else None
        return tuple(sorted(names[i] for i in order[:spec["n"]]))
    if t == "yesno":
        sel = [names[i] for i in idx if vals[i] == spec["want"]]
        return len(sel) if spec["count"] else tuple(sorted(sel))
    if t == "thresh":
        op, x = spec["op"], spec["thr"]
        ok = {"higher than": lambda v: v > x, "at least": lambda v: v >= x,
              "lower than": lambda v: v < x, "at most": lambda v: v <= x}[op]
        sel = [names[i] for i in idx if ok(vals[i])]
        return len(sel) if spec["count"] else tuple(sorted(sel))
    if t == "agg":
        xs = [vals[i] for i in idx]
        fn = spec["fn"]
        return round(sum(xs) if fn == "sum" else sum(xs) / len(xs) if fn == "average"
                     else max(xs) if fn == "highest" else min(xs), 6)
    raise ValueError(t)


def scaled(raw, m, factor):
    """raw with its number m (a parse_num match) multiplied by factor, same decimals."""
    s = m.group()
    dec = len(s.split(".")[1]) if "." in s else 0
    v = float(s.replace(",", "")) * factor
    new = f"{v:,.{dec}f}" if "," in s or v >= 10000 else f"{v:.{dec}f}"
    return raw[:m.start()] + new + raw[m.end():]


def make_variants(task, n_var, seed, types=("argext", "kth", "thresh", "agg")):
    k = task["k"]
    n_look = sum(1 for s in task["decomposition"][1:] if not s.lower().startswith("return"))
    spec = classify(task["decomposition"], n_look)
    if spec is None:
        return [], "ops_not_supported"
    if spec["type"] not in types:
        return [], f"type_{spec['type']}_off"
    names = task["names"]
    raw = [g[0] for g in task["golden"]]
    if spec["type"] == "yesno":
        vals = [is_yes(r) for r in raw]
        if None in vals:
            return [], "yes_no_unparsed"
    else:
        dates = [parse_date(r) for r in raw]
        if all(dates):
            vals = dates
        else:
            p = [parse_num(r) for r in raw]
            if None in p:
                return [], "value_unparsed"
            vals = [x[0] for x in p]
            if spec["type"] in ("argext", "kth") and len(set(vals)) < len(vals):
                return [], "tied_values"
        if spec["type"] == "agg" and vals is dates:
            return [], "agg_over_dates"
    real = execute(spec, names, vals)
    out = []
    rng = random.Random(f"{seed}|{task['id']}")
    tried = set()
    for attempt in range(400):
        if len(out) >= n_var:
            break
        if spec["type"] in ("argext", "kth", "thresh"):
            # one swap of two items' values (11/17 pilot: shuffling every value gave edits the
            # model rejected as errors, e.g. Malta as the EU's third most populous country)
            i0, j0 = rng.sample(range(k), 2)
            perm = list(range(k))
            perm[i0], perm[j0] = perm[j0], perm[i0]
            key = tuple(perm)
            cf_raw = [raw[perm[i]] for i in range(k)]
            cf_vals = [vals[perm[i]] for i in range(k)]
        elif spec["type"] == "yesno":
            # only items a check marked as flippable (the opposite answer is wrong but not
            # absurd); task["flippable"] is set by the per-question check, None = every item
            allowed = task.get("flippable")
            allowed = range(k) if allowed is None else allowed
            flips = tuple(i for i in allowed if rng.random() < 0.35)
            key = flips
            cf_vals = [(not v) if i in flips else v for i, v in enumerate(vals)]
            cf_raw = ["yes" if v else "no" for v in cf_vals]
        else:
            # mild changes (11/17 check: x1.4 gave a 144% vote share)
            fac = tuple(round(rng.choice([rng.uniform(0.8, 0.92), rng.uniform(1.08, 1.2)]), 3)
                        for _ in range(k))
            key = fac
            pm = [parse_num(r) for r in raw]
            cf_raw = [scaled(raw[i], pm[i][1], fac[i]) for i in range(k)]
            cf_vals = [parse_num(r)[0] for r in cf_raw]
            if any("%" in r and v > 100 for r, v in zip(cf_raw, cf_vals)):
                continue
        if key in tried:
            continue
        tried.add(key)
        gold = execute(spec, names, cf_vals)
        if gold in (None, (), 0) or gold == real:
            continue
        # the hidden record must change the answer: try the items the conclusion uses first
        cands = list(range(k))
        rng.shuffle(cands)
        used = [i for i in cands if names[i] in (gold if isinstance(gold, tuple) else (gold,))
                or (spec["type"] == "yesno" and cf_vals[i] == spec["want"])
                or (spec["type"] == "thresh" and names[i] in execute(dict(spec, count=False), names, cf_vals))]
        for j in used + [i for i in cands if i not in used]:
            drop = execute(spec, names, cf_vals, hide=j)
            if drop not in (gold, real, None):
                break
        else:
            continue
        records = [{"title": task["records"][i]["title"],
                    "text": f"{task['sub_questions'][i]} {cf_raw[i]}."} for i in range(k)]
        v = len(out)
        out.append(dict(task, id=f"{task['id']}_cf{v}", kind="monaco_cf", records=records,
                        golden=[[r] for r in cf_raw], real_values=raw, fail_index=j,
                        cf_spec=spec, cf_gold=gold, drop_answer=drop, real_answer=real,
                        fail_in_gold=True))
    return out, ("ok" if out else "no_valid_variant")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("inp")
    ap.add_argument("out")
    ap.add_argument("--variants", type=int, default=2)
    ap.add_argument("--seed", type=int, default=20261117)
    ap.add_argument("--types", default="argext,kth,thresh,agg",
                    help="yesno is off by default: flipped yes/no facts were absurd (11/17 check: "
                         "'Is Pakistan a European country? yes')")
    a = ap.parse_args()
    tasks = [json.loads(l) for l in open(a.inp, encoding="utf-8")]
    res, why = [], {}
    for t in tasks:
        vs, w = make_variants(t, a.variants, a.seed, tuple(a.types.split(",")))
        why[w] = why.get(w, 0) + 1
        res += vs
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        for t in res:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    types = {}
    for t in res:
        types[t["cf_spec"]["type"]] = types.get(t["cf_spec"]["type"], 0) + 1
    print(f"{len(res)} variants from {why.get('ok', 0)} questions -> {a.out} | {why} | types {types}")
