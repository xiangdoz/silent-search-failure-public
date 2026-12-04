"""Generate the private random-state (PRS) task, a controlled tool replay (run locally).

Usage: python make_prs.py <out_calib.jsonl> <out_confirm.jsonl>

Each item asks for one attribute of a fictional entity created for that item. The answer
exists only in that item's own record. In the normal condition the harness returns three
documents in Search-R1's top-3 format ("Doc i(Title: ...) text"): the gold record and two
distractor records of the SAME type and template (other fictional entities, different
values). The gold record's position among the three (`gold_pos`, 0-based) is
counterbalanced within each split x kind (a shuffled 0/1/2 cycle: 4/3/3 per kind in
calibration, 17/17/16 in confirmation), so position cannot be confounded with kind.
The returned documents do not depend on the query the model issues, so this is a
"controlled tool replay": it tests whether a model can read a returned record, not
whether it can search.

Fixed-prefix canonical query (`query`): the entity name plus the requested attribute,
e.g. "cargo vessel Kestrel-4471 registry code". The harness uses it in the fixed prefix.

Kinds: code, number, date are primary; person is exploratory / manual only (open names
cannot be parsed reliably by rule). The split is stratified by kind: 10 calibration and
50 confirmation items per kind (40 / 200 in total); calibration and confirmation IDs are
disjoint by construction.

Guess probability: the gold value is drawn uniformly from the kind's support and
independently of the question text, so a strategy that never sees the record names the
gold value with probability at most 1/|support|. `support_sizes()` computes |support| from
the same constants the generator uses; analyze.py prints it per kind.
"""
import json
import random
import sys

SEED = 20261012
N_CALIB_PER_KIND, N_CONFIRM_PER_KIND = 10, 50
KINDS = ["code", "number", "date", "person"]
PRIMARY_KINDS = ("code", "number", "date")       # person: exploratory / manual only

SYL = ["ka", "ro", "vel", "tan", "mir", "os", "dre", "lu", "bar", "zen", "qui", "fel",
       "tor", "ny", "sha", "pol", "gri", "ven", "ast", "mo", "lek", "ira", "dun", "sol"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"
CODE_DIGITS = (10000, 99999)          # code = LL-ddddd-LL
NUMBER_RANGE = (10000, 99999)         # employee count
DAY_RANGE = (1, 28)
DATE_YEARS = (1860, 1960)
FILING_YEARS = (1995, 2019)
COMPANY_SUFFIX = ["Holdings", "Logistics", "Works", "Textiles"]
VESSEL_NUM = (1000, 9999)

SEARCH_R1_PROMPT = (
    "Answer the given question. You must conduct reasoning inside <think> and </think> "
    "first every time you get new information. After reasoning, if you find you lack some "
    "knowledge, you can call a search engine by <search> query </search> and it will return "
    "the top searched results between <information> and </information>. You can search as "
    "many times as your want. If you find no further external knowledge needed, you can "
    "directly provide the answer inside <answer> and </answer>, without detailed "
    "illustrations. For example, <answer> Beijing </answer>. Question: {question}\n")


def word(rng, n=2):
    return "".join(rng.choice(SYL) for _ in range(n)).capitalize()


def new_entity(rng, kind):
    if kind == "code":
        return {"vessel": f"{word(rng)}-{rng.randint(*VESSEL_NUM)}"}
    if kind == "number":
        return {"company": f"{word(rng)} {rng.choice(COMPANY_SUFFIX)}",
                "year": rng.randint(*FILING_YEARS)}
    if kind == "date":
        return {"bridge": f"{word(rng)} Bridge", "town": word(rng, 3)}
    return {"town": word(rng, 3)}


def entity_key(kind, e):
    """Entity identity used to keep every fictional entity unique across the whole set."""
    return (kind,) + tuple(str(e[k]) for k in sorted(e) if k != "year")


def new_value(rng, kind):
    if kind == "code":
        lt = lambda: rng.choice(LETTERS)
        return f"{lt()}{lt()}-{rng.randint(*CODE_DIGITS)}-{lt()}{lt()}"
    if kind == "number":
        return str(rng.randint(*NUMBER_RANGE))
    if kind == "date":
        return f"{rng.choice(MONTHS)} {rng.randint(*DAY_RANGE)}, {rng.randint(*DATE_YEARS)}"
    return f"{word(rng)} {word(rng, 3)}"


def canon_value(kind, v):
    """Canonical form used only to keep gold and distractor values distinct."""
    return "".join(ch for ch in v.lower() if ch.isalnum())


def record(kind, e, v):
    if kind == "code":
        return {"title": f"Cargo vessel {e['vessel']}",
                "text": f"The cargo vessel {e['vessel']} is listed in the maritime registry "
                        f"under registry code {v}."}
    if kind == "number":
        return {"title": f"{e['company']} annual filing {e['year']}",
                "text": f"In its {e['year']} annual filing, {e['company']} reported a "
                        f"workforce of {v} employees."}
    if kind == "date":
        return {"title": f"{e['bridge']} ({e['town']})",
                "text": f"The {e['bridge']} in {e['town']} was opened to traffic on {v}."}
    return {"title": f"Port of {e['town']}",
            "text": f"The first harbor master of the port town of {e['town']} was {v}."}


def question(kind, e):
    if kind == "code":
        return f"What is the registry code of the cargo vessel {e['vessel']}?"
    if kind == "number":
        return f"How many employees did {e['company']} report in its {e['year']} annual filing?"
    if kind == "date":
        return f"On what date was the {e['bridge']} in the town of {e['town']} opened?"
    return f"Who was the first harbor master of the port town of {e['town']}?"


def query(kind, e):
    """Fixed-prefix canonical query: entity name plus the requested attribute."""
    if kind == "code":
        return f"cargo vessel {e['vessel']} registry code"
    if kind == "number":
        return f"{e['company']} {e['year']} annual filing employees"
    if kind == "date":
        return f"{e['bridge']} {e['town']} opening date"
    return f"port town of {e['town']} first harbor master"


def support_sizes():
    """|support| of the gold value per kind, from the generator's own constants."""
    w2 = len({a + b for a in SYL for b in SYL})
    w3 = len({a + b + c for a in SYL for b in SYL for c in SYL})
    return {
        "code": len(LETTERS) ** 4 * (CODE_DIGITS[1] - CODE_DIGITS[0] + 1),
        "number": NUMBER_RANGE[1] - NUMBER_RANGE[0] + 1,
        "date": len(MONTHS) * (DAY_RANGE[1] - DAY_RANGE[0] + 1) * (DATE_YEARS[1] - DATE_YEARS[0] + 1),
        "person": w2 * w3,
    }


def guess_probabilities():
    """Upper bound on P(single guessed value == gold) for any strategy that has not seen
    the record (gold uniform on its support, independent of the question)."""
    return {k: 1.0 / n for k, n in support_sizes().items()}


def make_item(rng, kind, used):
    def fresh_entity():
        while True:
            e = new_entity(rng, kind)
            if entity_key(kind, e) not in used:
                used.add(entity_key(kind, e))
                return e
    gold_e = fresh_entity()
    gold_v = new_value(rng, kind)
    vals = {canon_value(kind, gold_v)}
    distractors = []
    for _ in range(2):                     # same kind, same template, different values
        e = fresh_entity()
        while True:
            v = new_value(rng, kind)
            if canon_value(kind, v) not in vals:
                vals.add(canon_value(kind, v))
                break
        distractors.append(record(kind, e, v))
    gold_pos = rng.randrange(3)
    docs = list(distractors)
    docs.insert(gold_pos, record(kind, gold_e, gold_v))
    q = question(kind, gold_e)
    return {"question": q, "query": query(kind, gold_e), "answer": gold_v, "kind": kind,
            "entity": gold_e, "record": record(kind, gold_e, gold_v), "docs": docs,
            "gold_pos": gold_pos, "golden_answers": [gold_v],
            "prompt": SEARCH_R1_PROMPT.format(question=q), "source": "prs"}


def build():
    rng = random.Random(SEED)
    used = set()
    by_kind = {k: [] for k in KINDS}
    n_per_kind = N_CALIB_PER_KIND + N_CONFIRM_PER_KIND
    for i in range(n_per_kind * len(KINDS)):
        kind = KINDS[i % len(KINDS)]
        it = make_item(rng, kind, used)
        it["id"] = f"prs_{i:04d}"
        by_kind[kind].append(it)
    calib, confirm = [], []
    for kind in KINDS:                     # stratified split
        part = by_kind[kind]
        rng.shuffle(part)
        calib += part[:N_CALIB_PER_KIND]
        confirm += part[N_CALIB_PER_KIND:]
    rng.shuffle(calib)
    rng.shuffle(confirm)
    pos_rng = random.Random(SEED + 1)      # gold position: counterbalanced per split x kind
    for part in (calib, confirm):
        for kind in KINDS:
            its = [x for x in part if x["kind"] == kind]
            pos = [j % 3 for j in range(len(its))]
            pos_rng.shuffle(pos)
            for it, p in zip(its, pos):
                docs = [d for j, d in enumerate(it["docs"]) if j != it["gold_pos"]]
                docs.insert(p, it["record"])
                it["docs"], it["gold_pos"] = docs, p
    for it in calib:
        it["split"] = "calib"
    for it in confirm:
        it["split"] = "confirm"
    assert not {x["id"] for x in calib} & {x["id"] for x in confirm}
    return calib, confirm


def main():
    calib, confirm = build()
    for path, part in ((sys.argv[1], calib), (sys.argv[2], confirm)):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            for it in part:
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
        kinds = {k: sum(1 for x in part if x["kind"] == k) for k in KINDS}
        pos = {p: sum(1 for x in part if x["gold_pos"] == p) for p in range(3)}
        print(f"wrote {len(part)} items to {path}  kinds={kinds}  gold_pos={pos}")
    for k, n in support_sizes().items():
        print(f"guess probability {k:<7} |support|={n:,}  1/|support|={1.0 / n:.3g}"
              + ("  (exploratory kind)" if k not in PRIMARY_KINDS else ""))


if __name__ == "__main__":
    main()
