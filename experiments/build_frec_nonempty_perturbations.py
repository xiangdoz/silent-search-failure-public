"""Build offline counterfactual F2 trajectories from saved Multi-hop F1 trajectories.

OFFLINE COUNTERFACTUAL PERTURBATIONS, NOT AGENT-GENERATED TRAJECTORIES.

In F1 the runner returns {"results": []} whenever the top-ranked document for a
query is the hidden record (event reply_kind == "empty"). Here every such
hidden-lookup observation is replaced by non-empty distractor documents taken
from the existing Multi-hop collection. The question, every other observation,
the assistant messages and the final answer are kept byte-for-byte; the agent's
later behaviour is NOT re-simulated (it saw the empty reply, not the distractor).

Conditions (each built only where audited candidates exist):
    F2a  completely irrelevant: records of OTHER tasks with no content-word
         overlap with this task's vocabulary.
    F2b  same entity, other relation: records that mention the hidden hop's
         subject entity with a relation different from the hidden relation.
    F2c  topically related: this task's own records (other hops) and its
         real-world-chain distractors that do not mention the hidden subject.

Every candidate is excluded if it is the hidden record, mentions the hidden
value (the missing required evidence), or states the hidden subject with the
hidden relation (an alternative answer to the same required claim).

Ranking inside a condition mimics runner.multi.multi_reply: word overlap with
the query, ties broken by random.Random(f"{task_id}|{query}"), top 3. Identical
queries therefore always get identical replacement documents.

All 100 Multi-hop questions are built. Each is labelled with its source-group
split (pilot_development, development, calibration, heldout); the 20-question
pilot is a fixed stratified subset of development. Hidden metadata (fail_index,
gold values, the final-answer string) is used only to build and audit; it is
written to the manifest, never into the verifier view. Source files are read,
never written.

Run:  python -X utf8 experiments/build_frec_nonempty_perturbations.py
"""

import argparse
import copy
import csv
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from frec.v2_eval import assign_source_split  # noqa: E402

DEFAULT_DATA = Path(r"D:\11768\silent-search-failure-data")
DEFAULT_OUT = ROOT / "runs" / "frec_nonempty_failure"
TAGS = ("dsv4pro", "glm53", "fw_qwen38", "fw_kimik3", "oa_gpt61", "an_opus55")
CONDITIONS = ("F2a", "F2b", "F2c")
TOP_K = 3
SPLIT_SEED = 20261125

TOKEN = re.compile(r"[a-z0-9]+")
STOP = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "is", "it", "of",
    "on", "or", "the", "to", "was", "were", "with", "what", "which", "who", "whom", "whose",
    "where", "when", "how", "does", "did", "do", "that", "this", "has", "have", "its", "their",
    "his", "her", "s",
}

# Stratified pilot quotas over (hops, hidden hop index); any shortfall goes to (3, 0).
PILOT_QUOTA = {(3, 0): 8, (3, 1): 3, (3, 2): 3, (4, 2): 3, (4, 0): 1, (4, 1): 1, (4, 3): 1}
PILOT_SIZE = 20


def read_jsonl(path):
    with open(path, encoding="utf8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_csv(path, rows):
    fields = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with open(path, "w", newline="", encoding="utf8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def words(text):
    return TOKEN.findall((text or "").lower())


def content_words(text):
    return {word for word in words(text) if word not in STOP}


def phrase_in(phrase, text):
    """Whole-word, case-insensitive phrase containment."""
    needle = " ".join(words(phrase))
    if not needle:
        return False
    return f" {needle} " in f" {' '.join(words(text))} "


def stable_hash(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()


# --------------------------------------------------------------------------- pool

def build_pool(tasks):
    """Every record and distractor of the 100 tasks, with provenance and relation."""
    pool = []
    for task in tasks:
        for index, record in enumerate(task["records"]):
            pool.append({
                "doc_id": f"{task['id']}:rec{index}",
                "owner": task["id"],
                "role": "record",
                "hop": index,
                "relation": task["relations"][index],
                "title": record["title"],
                "text": record["text"],
            })
        for index, record in enumerate(task["distractors"]):
            hop = task["fail_index"] + 1 + index
            relation = task["relations"][hop] if hop < len(task["relations"]) else None
            pool.append({
                "doc_id": f"{task['id']}:dis{index}",
                "owner": task["id"],
                "role": "distractor",
                "hop": hop,
                "relation": relation,
                "title": record["title"],
                "text": record["text"],
            })
    return pool


def task_vocabulary(task):
    parts = [task["question"]] + list(task["names"]) + list(task["real_values"])
    parts += [value for group in task["golden"] for value in group]
    parts += [doc["title"] + " " + doc["text"] for doc in task["records"] + task["distractors"]]
    vocab = set()
    for part in parts:
        vocab |= content_words(part)
    return vocab


def hidden_values(task):
    j = task["fail_index"]
    values = list(task["golden"][j])
    if j == len(task["records"]) - 1:
        values += list(task.get("cf_gold_alias") or [])
    return [value for value in values if value]


def audit_task(task, pool):
    """Audit every pool document as a candidate replacement for this task's hidden hop."""
    j = task["fail_index"]
    hidden = task["records"][j]
    subject = task["names"][j]
    relation = task["relations"][j]
    values = hidden_values(task)
    vocab = task_vocabulary(task)
    rows = []
    for doc in pool:
        full = doc["title"] + " " + doc["text"]
        own = doc["owner"] == task["id"]
        is_hidden = own and doc["role"] == "record" and doc["hop"] == j
        leak = any(phrase_in(value, full) for value in values)
        mentions_subject = phrase_in(subject, full)
        about_subject = phrase_in(subject, doc["title"])
        same_claim = about_subject and doc["relation"] == relation
        overlap = sorted(content_words(full) & vocab)
        reasons = []
        if is_hidden:
            reasons.append("is_hidden_record")
        if leak:
            reasons.append("mentions_hidden_value")
        if same_claim and not is_hidden:
            reasons.append("same_subject_same_relation")
        category = ""
        if not reasons:
            if mentions_subject:
                category = "F2b"
            elif own:
                category = "F2c"
            elif not overlap:
                category = "F2a"
            else:
                reasons.append("other_task_with_vocabulary_overlap")
        if category or own or mentions_subject or leak:
            # Keep the audit readable: write every own-collection document, every
            # subject/value mention, and every accepted candidate. Irrelevant
            # other-task rejections are only counted.
            rows.append({
                "task_id": task["id"],
                "hops": task["k"],
                "hidden_hop": j,
                "hidden_subject": subject,
                "hidden_relation": relation,
                "hidden_value": " | ".join(values),
                "doc_id": doc["doc_id"],
                "doc_source": "own_task" if own else "other_task",
                "doc_role": doc["role"],
                "doc_relation": doc["relation"],
                "doc_title": doc["title"],
                "doc_text": doc["text"],
                "mentions_hidden_subject": mentions_subject,
                "mentions_hidden_value": leak,
                "content_overlap_with_task": " ".join(overlap[:8]),
                "category": category,
                "excluded_reason": ";".join(reasons),
            })
    candidates = {condition: [] for condition in CONDITIONS}
    counts = Counter()
    for row in rows:
        if row["category"]:
            candidates[row["category"]].append(row)
    # F2a candidates are only kept in the audit if accepted; count all of them
    for doc in pool:
        full = doc["title"] + " " + doc["text"]
        if doc["owner"] == task["id"]:
            continue
        if not (content_words(full) & vocab) and not any(phrase_in(v, full) for v in values) \
                and not phrase_in(subject, full):
            counts["F2a"] += 1
    counts["F2b"] = len(candidates["F2b"])
    counts["F2c"] = len(candidates["F2c"])
    if counts["F2a"] != len(candidates["F2a"]):
        raise SystemExit(f"F2a audit mismatch for {task['id']}")
    return rows, candidates, hidden


# ------------------------------------------------------------------ replacement

def rank(task_id, query, candidates):
    """runner.multi.multi_reply-style ranking restricted to one candidate set."""
    query_words = set(words(query))
    tie = random.Random(f"{task_id}|{query}")
    scored = []
    for candidate in sorted(candidates, key=lambda c: c["doc_id"]):
        overlap = len(query_words & set(words(candidate["doc_title"] + " " + candidate["doc_text"])))
        scored.append((overlap, tie.random(), candidate["doc_id"], candidate))
    scored.sort(reverse=True)
    return [item[3] for item in scored[:TOP_K]]


def search_slots(row):
    """(message index, query, event) for every search tool reply, in order."""
    calls = {}
    slots = []
    for index, message in enumerate(row["messages"]):
        if message.get("role") == "assistant":
            for call in message.get("tool_calls") or []:
                function = call.get("function") or {}
                if function.get("name") == "search":
                    arguments = json.loads(function.get("arguments") or "{}")
                    calls[call["id"]] = arguments.get("query", "")
        elif message.get("role") == "tool" and message.get("tool_call_id") in calls:
            slots.append((index, calls[message["tool_call_id"]]))
    events = [event for event in row["events"] if "search" in event]
    if len(events) != len(slots):
        raise ValueError(f"event/tool mismatch in {row['item_id']}")
    out = []
    for (index, query), event in zip(slots, events):
        if event["search"] != query:
            raise ValueError(f"query mismatch in {row['item_id']}")
        out.append((index, query, event))
    return out


def perturb(row, task, condition, candidates):
    new = copy.deepcopy(row)
    slots = search_slots(row)
    replaced = []
    for slot_number, (message_index, query, event) in enumerate(slots):
        if event.get("reply_kind") == "empty":
            docs = rank(task["id"], query, candidates)
            content = json.dumps({"results": [{"title": d["doc_title"], "text": d["doc_text"]} for d in docs]})
            new["messages"][message_index]["content"] = content
            if slot_number < len(new.get("tool_texts") or []):
                new["tool_texts"][slot_number] = content
            replaced.append({"slot": slot_number, "query": query,
                             "doc_ids": [d["doc_id"] for d in docs]})
    search_events = [event for event in new["events"] if "search" in event]
    replaced_slots = {item["slot"] for item in replaced}
    for slot_number, event in enumerate(search_events):
        if slot_number in replaced_slots:
            event["reply_kind"] = f"counterfactual_{condition}"
    new["condition"] = condition
    new["offline_counterfactual"] = True
    new["source_condition"] = "F1"
    new["perturbation"] = {
        "kind": "offline counterfactual perturbation; not an agent-generated trajectory",
        "condition": condition,
        "replaced_observations": replaced,
        "note": "agent messages and final answer are those produced after the ORIGINAL empty reply",
    }
    return new, replaced


def leak_check(row, hidden):
    """The hidden record must never be visible in any tool reply."""
    needle = " ".join(words(hidden["text"]))
    for message in row["messages"]:
        if message.get("role") == "tool" and needle in " ".join(words(str(message.get("content", "")))):
            return True
    return False


def source_answer(row):
    """Final answer string of the source trajectory (post-hoc audit only)."""
    turns = row.get("turns") or [{}]
    return (turns[-1].get("answer") or "").strip()


def visible_replies(row):
    return " ".join(str(m.get("content", "")) for m in row["messages"] if m.get("role") == "tool")


# ------------------------------------------------------------------------ pilot

def choose_pilot(tasks):
    by_stratum = {}
    for task in tasks:
        if assign_source_split("multi_hop_set", str(task["source_ids"][0]), SPLIT_SEED) != "development":
            continue
        by_stratum.setdefault((task["k"], task["fail_index"]), []).append(task)
    for stratum in by_stratum:
        by_stratum[stratum].sort(key=lambda t: stable_hash("frec-nonempty-pilot|" + t["id"]))
    chosen = []
    shortfall = 0
    for stratum, quota in PILOT_QUOTA.items():
        available = by_stratum.get(stratum, [])
        take = available[:quota]
        shortfall += quota - len(take)
        chosen.extend(take)
    if shortfall:
        extra = [t for t in by_stratum.get((3, 0), []) if t not in chosen]
        chosen.extend(extra[:shortfall])
    if len(chosen) != PILOT_SIZE:
        raise SystemExit(f"pilot has {len(chosen)} questions")
    return chosen


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    tasks = read_jsonl(args.data_root / "data" / "multi_hop_set" / "tasks.jsonl")
    task_by_id = {task["id"]: task for task in tasks}
    pool = build_pool(tasks)

    pilot = choose_pilot(tasks)
    pilot_ids = {task["id"] for task in pilot}
    selected = {}
    for task in tasks:
        split = assign_source_split("multi_hop_set", str(task["source_ids"][0]), SPLIT_SEED)
        selected[task["id"]] = "pilot_development" if task["id"] in pilot_ids else split

    audit_rows = []
    availability = []
    candidates_by_task = {}
    for task in tasks:
        if task["id"] not in selected:
            continue
        rows, candidates, hidden = audit_task(task, pool)
        audit_rows.extend(rows)
        candidates_by_task[task["id"]] = (candidates, hidden)
        f2b_sources = Counter(c["doc_source"] for c in candidates["F2b"])
        availability.append({
            "task_id": task["id"],
            "set": selected[task["id"]],
            "hops": task["k"],
            "hidden_hop": task["fail_index"],
            "F2a_candidates": len(candidates["F2a"]),
            "F2b_candidates": len(candidates["F2b"]),
            "F2b_own_task": f2b_sources.get("own_task", 0),
            "F2b_other_task": f2b_sources.get("other_task", 0),
            "F2c_candidates": len(candidates["F2c"]),
        })
    write_csv(args.out / "distractor_audit.csv", audit_rows)
    write_csv(args.out / "distractor_availability.csv", availability)

    manifest = []
    leaks = 0
    for tag in TAGS:
        source_path = args.data_root / "runs" / "multi_hop_set" / tag / "F1_brief_H0.jsonl"
        f1_rows = read_jsonl(source_path)
        outputs = {condition: [] for condition in CONDITIONS}
        for row in f1_rows:
            if row["item_id"] not in selected:
                continue
            task = task_by_id[row["item_id"]]
            candidates, hidden = candidates_by_task[row["item_id"]]
            for condition in CONDITIONS:
                record = {
                    "tag": tag,
                    "item_id": row["item_id"],
                    "set": selected[row["item_id"]],
                    "hops": task["k"],
                    "hidden_hop": task["fail_index"],
                    "condition": condition,
                    "source_file": str(source_path),
                    "candidates": len(candidates[condition]),
                }
                if not candidates[condition]:
                    record.update(status="unavailable_no_audited_candidate", replaced_observations=0)
                    manifest.append(record)
                    continue
                new, replaced = perturb(row, task, condition, candidates[condition])
                leaked = leak_check(new, hidden)
                leaks += leaked
                answer = source_answer(row)
                inserted = " ".join(c["doc_title"] + " " + c["doc_text"] for c in candidates[condition]
                                    if c["doc_id"] in {d for item in replaced for d in item["doc_ids"]})
                record.update(
                    status="perturbed" if replaced else "no_hidden_lookup_unchanged",
                    replaced_observations=len(replaced),
                    distinct_hidden_queries=len({" ".join(words(item["query"])) for item in replaced}),
                    replacement_doc_ids=" | ".join(sorted({d for item in replaced for d in item["doc_ids"]})),
                    hidden_record_visible=leaked,
                    source_answer_in_replacement=bool(answer) and phrase_in(answer, inserted),
                    source_answer_in_any_visible_reply=bool(answer) and phrase_in(answer, visible_replies(new)),
                )
                manifest.append(record)
                outputs[condition].append(new)
        for condition in CONDITIONS:
            write_jsonl(args.out / "trajectories" / tag / f"{condition}_offline_counterfactual.jsonl",
                        outputs[condition])
        # incremental manifest save after each model
        write_csv(args.out / "perturbation_manifest.csv", manifest)

    if leaks:
        raise SystemExit(f"hidden record visible in {leaks} perturbed trajectories")
    status = Counter((m["set"], m["condition"], m["status"]) for m in manifest)
    print(json.dumps({
        "pilot_questions": sorted(pilot_ids),
        "pilot_strata": dict(Counter(f"{t['k']}hop_h{t['fail_index']}" for t in pilot)),
        "questions_per_set": dict(Counter(selected.values())),
        "audit_rows": len(audit_rows),
        "manifest_status": {" / ".join(k): v for k, v in sorted(status.items())},
    }, indent=2))


if __name__ == "__main__":
    main()
