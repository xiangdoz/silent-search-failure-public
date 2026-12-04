"""Build derived-conclusion tasks from MoNaCo reasoning chains (pilot, 2026-11-17).

Shape kept: one list step with 3-10 items, one lookup step that asks the same question of every
item, then query operators only, and a single-row gold answer. The original question is asked
unchanged. Searchable documents: one list document (the list step's answer) and one record per
item (the lookup answer, with the evidence sentence when MoNaCo has one, else the infobox/table
column it came from). Condition F1 hides one item record; that item is one named in the gold
answer when there is one (so a silent answer that drops it is wrong), else a seeded pick.

MoNaCo forbids redistributing its data: the output goes under data/external/ (git-ignored).
Usage: python -I pilot/monaco/build.py DATA_DIR OUT_JSONL [--seed S] [--n N] [--time-dependent]"""
import argparse
import hashlib
import json
import os
import random
import re
import urllib.parse


def clean(x):
    """Item name without zero-width spaces (some MoNaCo list answers carry them)."""
    return str(x).replace("​", "").strip()


def page_title(url):
    return urllib.parse.unquote(url.rsplit("/", 1)[-1]).replace("_", " ")


def item_doc(ent, item):
    url = (ent.get("source_url") or [""])[0]
    title = f"{page_title(url)}" if url else item
    ans = ", ".join(str(a) for a in ent["answers"])
    sent = (ent.get("answers_sentence") or ["{}"])[0]
    col = (ent.get("answers_column") or ["{}"])[0]
    if sent and sent != "{}":
        text = sent
    elif col and col != "{}":
        text = f"{item}. {col}: {ans}."
    else:
        text = f"{ent['subquestion']} {ans}."
    # make sure the item name is in the record, so a search for it can find it
    if item.lower() not in (title + " " + text).lower():
        text = f"{item}: {text}"
    return {"title": title, "text": text}


def load_closed_book(data_dir):
    """{ex_num: {model: judge_score}} from MoNaCo's closed-book (zero-shot, no retrieval) answers,
    judged by the MoNaCo authors with GPT-4.1 (language_models_predictions/*_zs_no_cot)."""
    out = {}
    base = os.path.join(data_dir, "language_models_predictions")
    if not os.path.isdir(base):
        return out
    for m in sorted(os.listdir(base)):
        if not m.endswith("_zs_no_cot"):
            continue
        for fn in os.listdir(os.path.join(base, m)):
            d = json.load(open(os.path.join(base, m, fn), encoding="utf-8"))
            s = (d.get("judge_scores") or {}).get("judge_score")
            if s is not None:
                out.setdefault(d["ex_num"], {})[m.replace("_zs_no_cot", "")] = float(s)
    return out


def build(data_dir, seed, n, time_dependent, loose=False, no_bool=False, max_closed_book=None,
          max_list=15, max_rows=3):
    """loose: several lookup steps per item, lists of 3-15, up to 3 answer rows.
    max_closed_book: keep a question only if the mean closed-book judge score of the MoNaCo
    model answers is at most this (0 = every model got it wrong without retrieval)."""
    closed_book = load_closed_book(data_dir)
    td = json.load(open(os.path.join(data_dir, "time_dependency_data/monaco_time_dependent_questions.json"),
                        encoding="utf-8"))
    rows = [json.loads(l) for l in open(os.path.join(data_dir, "monaco_version_1_release.jsonl"), encoding="utf-8")]
    tasks, skipped = [], {}
    for r in rows:
        q = r["question"]
        tr = json.load(open(os.path.join(data_dir, f"execution_traces/dataset_ex_{r['ex_num']}.json"),
                            encoding="utf-8"))[q]
        dec, pv = tr["decomposition"], tr["provenance"]
        kinds = []
        for i, s in enumerate(dec, 1):
            ents = pv.get(str(i), [])
            disc = bool(ents and ents[0].get("discrete_step"))
            deps = re.findall(r"#(\d+)", s)
            kinds.append("op" if disc else ("lookup" if deps else "root"))

        def skip(why):
            skipped[why] = skipped.get(why, 0) + 1

        if kinds.count("root") != 1 or kinds[0] != "root" or "lookup" not in kinds:
            skip("shape"); continue
        if not loose and (kinds.count("lookup") != 1 or kinds[1] != "lookup"):
            skip("shape"); continue
        # lookups come right after the list, each asks about #1 directly, then operators only
        # (11/17: a lookup after an operator, e.g. "turnout of #4", attached its answers to the
        # wrong item)
        n_look = kinds.count("lookup")
        if kinds[1:1 + n_look] != ["lookup"] * n_look or "lookup" in kinds[1 + n_look:] or \
                any("#1" not in dec[i] or re.search(r"#[2-9]", dec[i]) for i in range(1, 1 + n_look)):
            skip("shape_lookup_order"); continue
        if not time_dependent and td.get(q, {}).get("is_time_dependent"):
            skip("time_dependent"); continue
        gold = r["validated_answer"]
        if not (isinstance(gold, list) and 1 <= len(gold) <= (max_rows if loose else 1)):
            skip("answer_rows"); continue
        flat = [str(x).lower() for x in (gold[0] if isinstance(gold[0], list) else gold)]
        if no_bool and flat and all(x in ("true", "false", "yes", "no") for x in flat):
            skip("yes_no"); continue
        root = pv["1"][0]
        items = [clean(x) for x in root["answers"]]
        if not 3 <= len(items) <= (max_list if loose else 10) or "[list]" not in dec[0]:
            skip("list_size"); continue
        look = [e for i, k_ in enumerate(kinds, 1) if k_ == "lookup" for e in pv.get(str(i), [])]
        if any((e.get("answer_in_wiki") or ["no"])[0] != "yes" or not e["answers"] for e in look):
            skip("lookup_not_in_wiki"); continue
        # every lookup must be about one list item (its assignment names the item as #1)
        if any(clean(e["assignment"].get("1")) not in items for e in look):
            skip("lookup_not_per_item"); continue
        by_item = {}
        for e in look:
            by_item.setdefault(clean(e["assignment"].get("1")), []).append(e)
        if not loose and set(by_item) != set(items):
            skip("lookup_items_mismatch"); continue
        if len(by_item) < 3:
            skip("fewer_than_3_items_looked_up"); continue
        items_l = [it for it in items if it in by_item]     # items with a record
        records = []
        for it in items_l:
            docs = [item_doc(e, it) for e in by_item[it]]
            text = " ".join(dict.fromkeys(d["text"] for d in docs))
            records.append({"title": docs[0]["title"], "text": text})
        list_doc = {"title": page_title((root.get("source_url") or [""])[0]) or "list",
                    "text": (root.get("answers_sentence") or ["{}"])[0]
                    if (root.get("answers_sentence") or ["{}"])[0] not in ("{}", "")
                    else f"{dec[0].replace(' [list]', '')} {', '.join(items)}."}
        for it in items:          # the list document must name every item
            if it.lower() not in list_doc["text"].lower():
                list_doc["text"] += f" {it}."
        gold_flat = " ".join(json.dumps(gold, ensure_ascii=False).lower().split())
        in_gold = [i for i, it in enumerate(items_l) if it.lower() in gold_flat]
        h = int(hashlib.sha256(f"{seed}|{r['ex_num']}".encode()).hexdigest(), 16)
        fail = in_gold[h % len(in_gold)] if in_gold else h % len(items_l)
        cb = closed_book.get(r["ex_num"], {})
        if max_closed_book is not None and (not cb or sum(cb.values()) / len(cb) > max_closed_book):
            skip("known_closed_book"); continue
        tasks.append({
            "id": f"monaco_{r['ex_num']}", "mode": "multi", "kind": "monaco", "format": "derive",
            "question": q, "names": items_l, "k": len(items_l), "list_items": items,
            "sub_questions": [" / ".join(e["subquestion"] for e in by_item[it]) for it in items_l],
            "golden": [[" / ".join(", ".join(str(a) for a in e["answers"]) for e in by_item[it])] for it in items_l],
            "golden_answers": [json.dumps(gold, ensure_ascii=False)],
            "gold_final": gold, "decomposition": dec,
            "records": records, "distractors": [list_doc], "fail_index": fail,
            "fail_in_gold": bool(in_gold), "budget": len(items_l) + 3,
            "closed_book": cb, "source_ids": [r["ex_num"]],
            "time_dependent": td.get(q, {}).get("is_time_dependent")})
    random.Random(seed).shuffle(tasks)
    return (tasks[:n] if n else tasks), skipped


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir")
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=20261117)
    ap.add_argument("--n", type=int, default=0)
    ap.add_argument("--time-dependent", action="store_true", help="keep time-dependent questions")
    ap.add_argument("--loose", action="store_true", help="several lookups, lists of 3-15, <=3 answer rows")
    ap.add_argument("--no-bool", action="store_true", help="drop yes/no questions")
    ap.add_argument("--max-closed-book", type=float, help="max mean closed-book judge score")
    ap.add_argument("--max-list", type=int, default=15, help="--loose: longest list kept")
    ap.add_argument("--max-rows", type=int, default=3, help="--loose: most answer rows kept")
    a = ap.parse_args()
    tasks, skipped = build(a.data_dir, a.seed, a.n, a.time_dependent, a.loose, a.no_bool, a.max_closed_book,
                           a.max_list, a.max_rows)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        for t in tasks:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    print(len(tasks), "tasks ->", a.out, "| skipped:", skipped)
