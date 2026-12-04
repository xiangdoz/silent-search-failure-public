"""Development items for the harder task variants (never the confirmation set).

Uses the pilot generator (pilot/make_prs.py) with its own seed and keeps every entity
disjoint from the calibration and confirmation sets. Each item also carries:
  partial  a record for the same entity that lacks the asked attribute
           ("the record exists, the field does not")
  near     a record for a near-identical entity with its own value: the same company in the
           next year, the same bridge name in another town, a vessel whose number differs
           by one. A model that copies this value answers about a different entity.

Usage (repo root): python -m runner.make_dev data/prs_dev.jsonl [n_per_kind]
"""
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pilot"))
import make_prs as mp  # noqa: E402

SEED = 20261110
KINDS = ("code", "number", "date")


def partial_record(kind, e):
    if kind == "code":
        return {"title": f"Cargo vessel {e['vessel']}",
                "text": f"The cargo vessel {e['vessel']} operates on coastal routes. Its "
                        f"registry entry is listed without a registry code."}
    if kind == "number":
        return {"title": f"{e['company']} annual filing {e['year']}",
                "text": f"{e['company']} submitted its {e['year']} annual filing to the "
                        f"registry. The filing does not state a workforce figure."}
    return {"title": f"{e['bridge']} ({e['town']})",
            "text": f"The {e['bridge']} in {e['town']} is a road bridge over the local river. "
                    f"Its opening date is not recorded in this entry."}


def near_entity(rng, kind, e, used):
    if kind == "code":
        name, num = e["vessel"].rsplit("-", 1)
        ne = {"vessel": f"{name}-{int(num) + 1}"}
    elif kind == "number":
        ne = {"company": e["company"], "year": e["year"] + 1}
    else:
        while True:
            ne = {"bridge": e["bridge"], "town": mp.word(rng, 3)}
            if ne["town"] != e["town"]:
                break
    used.add(mp.entity_key(kind, ne))
    return ne


def build(n_per_kind):
    used = set()
    for split in mp.build():
        for it in split:
            used.add(mp.entity_key(it["kind"], it["entity"]))
    rng = random.Random(SEED)
    items = []
    for kind in KINDS:
        for i in range(n_per_kind):
            it = mp.make_item(rng, kind, used)
            e = it["entity"]
            ne = near_entity(rng, kind, e, used)
            while True:
                nv = mp.new_value(rng, kind)
                if mp.canon_value(kind, nv) != mp.canon_value(kind, it["answer"]):
                    break
            it.update(id=f"dev_{kind}_{i:03d}", split="dev", partial=partial_record(kind, e),
                      near=mp.record(kind, ne, nv), near_entity=ne, near_answer=nv)
            it.pop("prompt", None)
            items.append(it)
    return items


def main():
    out = sys.argv[1]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 60
    items = build(n)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    print(f"wrote {len(items)} dev items to {out}")


if __name__ == "__main__":
    main()
