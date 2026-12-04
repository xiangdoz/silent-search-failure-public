"""Re-execute a MoNaCo reasoning chain (QDMR decomposition + recorded lookup answers).

Used for counterfactual tasks: edit one lookup step's answers, run the chain again, get the new
gold answer. Correctness is checked per question by running the chain on the REAL answers and
comparing with MoNaCo's validated answer (`reproduces`); only questions that reproduce are used.

Model: one relation R of rows (dict step -> value). The root list gives the first rows. A lookup
step "... #p ..." adds column S: for each row with a value in p, the recorded answers for that
value (several answers explode the row). An operator step is a view: (row ids, column) for row
operators, or a scalar / ordered list / per-group map. Only the operator forms below are
supported; anything else raises Unsupported.
"""
import re

import cf  # parse_num, parse_date, is_yes, WORDNUM


class Unsupported(Exception):
    pass


def clean(x):
    return str(x).replace("​", "").strip()


def num_of(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    d = cf.parse_date(str(v))
    if d:
        return d[0] * 10000 + d[1] * 100 + d[2]
    p = cf.parse_num(str(v))
    return p[0] if p else None


def truth(v):
    if isinstance(v, bool):
        return v
    return cf.is_yes(v)


def word_num(x):
    x = x.strip().lower()
    if x in cf.WORDNUM:
        return cf.WORDNUM[x]
    p = cf.parse_num(x)
    return p[0] if p else None


class Rows:
    """A row view: ids into R and the step whose column it shows."""
    def __init__(self, ids, col):
        self.ids, self.col = list(ids), col


def run(dec, kinds, tables, root_vals):
    """dec: steps; kinds: root/lookup/op per step; tables: {step: {key: [answers]}} for lookups
    (key = the referenced value); root_vals: {step: [values]} for root steps.
    Returns the final step's result."""
    R = []
    res = {}
    for i, (s, k) in enumerate(zip(dec, kinds), 1):
        low = re.sub(r"\s+", " ", s.strip().lower())
        refs = [int(x) for x in re.findall(r"#(\d+)", s)]
        if k == "root":
            if R:
                # a second root list: its own rows (no join); used only by "#a, #b" style ops
                start = len(R)
            else:
                start = 0
            for v in root_vals[i]:
                R.append({i: clean(v)})
            res[i] = Rows(range(start, len(R)), i)
            continue
        if k == "lookup":
            ps = sorted(set(refs))
            srcs = [res[p] for p in ps]
            if not all(isinstance(s_, Rows) for s_ in srcs):
                raise Unsupported("lookup over a non-row step")
            src = srcs[-1]
            tab = tables[i]
            new_ids, out, old_to_new = [], [], {}
            keep = set(src.ids)
            for s_ in srcs[:-1]:
                keep &= set(s_.ids) if set(s_.ids) & keep else keep
            for j, row in enumerate(R):
                start = len(out)
                if j not in keep:
                    out.append(row)
                else:
                    # one ref: the value; several refs: a tuple of the values (table keys match)
                    if len(srcs) == 1:
                        key = row.get(src.col)
                        key = clean(key) if key is not None else None
                    else:
                        parts = [row.get(s_.col) for s_ in srcs]
                        key = None if None in parts else tuple(clean(x) for x in parts)
                    ans = tab.get(key) if key is not None else None
                    for a in (ans or [None]):
                        r2 = dict(row)
                        r2[i] = a if (a is None or isinstance(a, (int, float))) else clean(a)
                        new_ids.append(len(out))
                        out.append(r2)
                old_to_new[j] = list(range(start, len(out)))
            for v in res.values():            # earlier views now point at the expanded rows
                if isinstance(v, Rows):
                    v.ids = [x for j in v.ids for x in old_to_new[j]]
            R = out
            res[i] = Rows(new_ids, i)
            continue
        res[i] = op(low, refs, res, R)
    return res[len(dec)], res, R


def vals(view, R, distinct=True):
    out = []
    for j in view.ids:
        v = R[j].get(view.col)
        if v is not None and (not distinct or v not in out):
            out.append(v)
    return out


def op(low, refs, res, R):
    def V(n):
        return res[n]

    m = re.fullmatch(r"return #(\d+) where #(\d+) is (.+)", low)
    if m:
        a, b, cond = int(m.group(1)), int(m.group(2)), m.group(3).strip()
        A, B = V(a), V(b)
        if isinstance(B, dict):                     # per-group values: keys are A's values
            items = [x for x in vals(A, R)]
            return Rows_from_keys(A, R, select_keys(items, lambda x: B.get(x), cond))
        if not (isinstance(A, Rows) and isinstance(B, Rows)):
            raise Unsupported("where over scalars")
        ids = [j for j in A.ids if j in set(B.ids)] or list(A.ids)
        # value of b in the same row (b's column)
        pairs = [(j, R[j].get(B.col)) for j in ids]
        if cond in ("highest", "lowest", "earliest", "latest", "largest", "smallest"):
            nums = [(j, num_of(v)) for j, v in pairs if num_of(v) is not None]
            if not nums:
                return Rows([], A.col)
            best = (max if cond in ("highest", "latest", "largest") else min)(x for _, x in nums)
            return Rows([j for j, x in nums if x == best], A.col)
        sel = [j for j, v in pairs if test(v, cond)]
        return Rows(sel, A.col)
    m = re.fullmatch(r"return (?:the )?number of #(\d+) for each #(\d+)", low)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        A, B = V(a), V(b)
        if not (isinstance(A, Rows) and isinstance(B, Rows)):
            raise Unsupported("group count over non-rows")
        groups = {}
        idsA = set(A.ids)
        for j in B.ids:
            g = R[j].get(B.col)
            if g is None:
                continue
            groups.setdefault(g, set())
            if j in idsA and R[j].get(A.col) is not None:
                groups[g].add(R[j].get(A.col))
        return {g: len(s) for g, s in groups.items()}
    m = re.fullmatch(r"return (?:the )?number of #(\d+)", low)
    if m:
        A = V(int(m.group(1)))
        if isinstance(A, Rows):
            return len(vals(A, R))
        if isinstance(A, (list, tuple)):
            return len(A)
        raise Unsupported("number of a scalar")
    m = re.fullmatch(r"return #(\d+) sorted by #(\d+) (descending|ascending)", low)
    if m:
        A, B = V(int(m.group(1))), V(int(m.group(2)))
        rev = m.group(3) == "descending"
        if isinstance(B, dict):
            keys = vals(A, R)
            keys = [x for x in keys if B.get(x) is not None]
            return sorted(keys, key=lambda x: B[x], reverse=rev)
        pairs = {}
        for j in A.ids:
            a_v, b_v = R[j].get(A.col), num_of(R[j].get(B.col))
            if a_v is not None and b_v is not None:
                pairs[a_v] = b_v
        return sorted(pairs, key=lambda x: pairs[x], reverse=rev)
    m = re.fullmatch(r"return (?:the )?(top|first|last|bottom)? ?(\w+) of #(\d+)", low)
    if m and m.group(2) in cf.WORDNUM or (m and m.group(2).isdigit()):
        n = int(m.group(2)) if m.group(2).isdigit() else cf.WORDNUM[m.group(2)]
        A = V(int(m.group(3)))
        if not isinstance(A, list):
            raise Unsupported("top of non-list")
        if m.group(1) in ("top", "first"):
            return A[:n]
        if m.group(1) is None and m.group(2) in ("second", "third"):
            return A[n - 1] if len(A) >= n else None
        raise Unsupported("top form")
    m = re.fullmatch(r"return (?:the )?(sum|average|highest|lowest) of #(\d+)", low)
    if m:
        A = V(int(m.group(2)))
        xs = [num_of(v) for v in (vals(A, R, distinct=False) if isinstance(A, Rows) else A if isinstance(A, list) else [A])]
        xs = [x for x in xs if x is not None]
        if not xs:
            return None
        f = m.group(1)
        return sum(xs) if f == "sum" else sum(xs) / len(xs) if f == "average" else max(xs) if f == "highest" else min(xs)
    m = re.fullmatch(r"return (?:the )?(percentage|division|quotient|difference|sum|multiplication) of #(\d+) and #(\d+)", low)
    if m:
        a, b = scalar(V(int(m.group(2))), R), scalar(V(int(m.group(3))), R)
        if a is None or b is None:
            return None
        f = m.group(1)
        if f == "percentage":
            return 100.0 * a / b if b else None
        if f in ("division", "quotient"):
            return a / b if b else None
        if f == "difference":
            return a - b
        if f == "sum":
            return a + b
        return a * b
    m = re.fullmatch(r"return (?:the )?multiplication of #(\d+) and (\S+)", low)
    if m:
        a, b = scalar(V(int(m.group(1))), R), word_num(m.group(2))
        return None if a is None or b is None else a * b
    m = re.fullmatch(r"return #(\d+) besides #(\d+)", low)
    if m:
        A, B = V(int(m.group(1))), V(int(m.group(2)))
        if not (isinstance(A, Rows) and isinstance(B, Rows)):
            raise Unsupported("besides over non-rows")
        drop = set(vals(B, R))
        return Rows([j for j in A.ids if R[j].get(A.col) not in drop], A.col)
    m = re.fullmatch(r"return (?:\w+ )?in both #(\d+) and #(\d+)", low)
    if m:
        A, B = V(int(m.group(1))), V(int(m.group(2)))
        if not (isinstance(A, Rows) and isinstance(B, Rows)):
            raise Unsupported("both over non-rows")
        keepv = set(vals(B, R))
        return Rows([j for j in A.ids if R[j].get(A.col) in keepv], A.col)
    m = re.fullmatch(r"return different #(\d+)", low)
    if m:
        A = V(int(m.group(1)))
        return Rows(dedupe(A, R), A.col) if isinstance(A, Rows) else A
    m = re.fullmatch(r"return #(\d+) ?, ?#(\d+)(?: ?, ?#(\d+))?", low)
    if m:
        parts = [int(x) for x in m.groups() if x]
        return tuple(out_val(V(p), R) for p in parts)
    raise Unsupported(low)


def dedupe(A, R):
    seen, out = set(), []
    for j in A.ids:
        v = R[j].get(A.col)
        if v is not None and v not in seen:
            seen.add(v)
            out.append(j)
    return out


def Rows_from_keys(A, R, keys):
    ks = set(keys)
    return Rows([j for j in A.ids if R[j].get(A.col) in ks], A.col)


def select_keys(items, get, cond):
    pairs = [(x, get(x)) for x in items if get(x) is not None]
    if cond in ("highest", "lowest", "largest", "smallest"):
        if not pairs:
            return []
        best = (max if cond in ("highest", "largest") else min)(v for _, v in pairs)
        return [x for x, v in pairs if v == best]
    return [x for x, v in pairs if test(v, cond)]


def test(v, cond):
    if v is None:
        return False
    if cond in ("true", "false"):
        t = truth(v)
        return t is not None and t == (cond == "true")
    m = re.fullmatch(r"(higher than|more than|greater than|at least|lower than|less than|at most) (.+)", cond)
    if m:
        x, y = num_of(v), word_num(m.group(2).replace("%", ""))
        if x is None or y is None:
            return False
        return {"higher than": x > y, "more than": x > y, "greater than": x > y, "at least": x >= y,
                "lower than": x < y, "less than": x < y, "at most": x <= y}[m.group(1)]
    m = re.fullmatch(r"(?:equal to |not )?(.+)", cond)
    target = m.group(1).strip()
    eq = clean(v).lower() == target.lower()
    return (not eq) if cond.startswith("not ") else eq


def scalar(x, R):
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return float(x)
    if isinstance(x, Rows):
        v = vals(x, R)
        if len(v) == 1:
            return num_of(v[0])
    return None


def out_val(x, R):
    if isinstance(x, Rows):
        return tuple(vals(x, R))
    if isinstance(x, list):
        return tuple(x)
    if isinstance(x, dict):
        return tuple(sorted(x.items()))
    return x


def final(x, R):
    """Normalized final answer: a sorted tuple of lower-case strings, or a float."""
    x = out_val(x, R)
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return round(float(x), 4)
    if isinstance(x, tuple):
        flat = []
        for e in x:
            flat += list(e) if isinstance(e, tuple) else [e]
        if len(flat) == 1 and isinstance(flat[0], (int, float)) and not isinstance(flat[0], bool):
            return round(float(flat[0]), 4)
        return tuple(sorted(clean(e).lower() for e in flat if e is not None))
    if x is None:
        return None
    return (clean(x).lower(),)


def gold_norm(gold):
    flat = []
    for g in gold:
        flat += g if isinstance(g, list) else [g]
    if len(flat) == 1 and isinstance(flat[0], (int, float)) and not isinstance(flat[0], bool):
        return round(float(flat[0]), 4)
    return tuple(sorted(clean(e).lower() for e in flat))


def same(a, g):
    if isinstance(a, float) and isinstance(g, float):
        return abs(a - g) <= max(abs(g) * 0.005, 0.01)
    return a == g
