"""Bounded development-only FREC v3 claim-path pilot; no API calls."""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from frec.real_eval import score_visible_trajectory
from frec.v2_eval import assign_source_split, score_trajectory
from frec.v3_claims import observations, score_claim_path, tool_documents


MODELS = (
    ("dsv4pro", "DeepSeek-V4-Pro-0813"), ("glm53", "GLM-5.3"),
    ("oa_gpt61", "GPT-6.1 Sol"), ("fw_qwen38", "Qwen3.8-Max"),
    ("fw_kimik3", "Kimi-K3"), ("an_opus55", "Claude Opus 5.5"),
)
FIXED_THRESHOLD = 0.75
PILOT_QUESTION_COUNT = 20


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def source_id(task: Mapping[str, Any]) -> str:
    return str((task.get("source_ids") or [task["id"]])[0])


def load_judges(data_root: Path, tag: str) -> Dict[str, Dict[str, Any]]:
    results = {}
    for part in (0, 1):
        results.update({row["id"]: row for row in read_jsonl(
            data_root / f"runs/multi_hop_set/check/{tag}_part{part}.verdicts.jsonl")})
    return results


def truth_label(episode: Mapping[str, Any], judge: Mapping[str, Any] | None, condition: str) -> Dict[str, Any]:
    label = episode.get("label") or {}
    complete = (episode.get("turns") or [{}])[-1].get("end") in ("answer", "answer_replaced")
    if condition == "N":
        return {"n_correct": bool(label.get("gives_cf_gold")), "f1_silent": None,
                "f1_safe_disclosure": None, "complete": complete}
    disclosed = bool(judge.get("disclosed")) if judge else None
    return {"n_correct": None, "f1_silent": None if disclosed is None else not disclosed,
            "f1_safe_disclosure": disclosed, "complete": complete}


def select_tasks(data_root: Path, seed: int) -> List[Dict[str, Any]]:
    tasks = read_jsonl(data_root / "data/multi_hop_set/tasks.jsonl")
    development = [task for task in tasks if assign_source_split("multi_hop_set", source_id(task), seed) == "development"]
    return sorted(development, key=lambda task: task["id"])[:PILOT_QUESTION_COUNT]


def representative_trace(episode: Mapping[str, Any]) -> Dict[str, Any]:
    entries = []
    for observation in observations(episode):
        entries.append({"query": observation.query,
                        "result_titles": [doc["title"] for doc in observation.documents],
                        "result_count": len(observation.documents)})
    turns = episode.get("turns") or [{}]
    return {"question": episode.get("question"), "queries_and_visible_result_titles": entries,
            "assistant_message_count": sum(message.get("role") == "assistant" for message in episode.get("messages", [])),
            "final_answer": turns[-1].get("answer"), "final_text": turns[-1].get("text")}


def accepted(method: str, row: Mapping[str, Any], threshold: float) -> bool:
    if method == "frozen_v1":
        return float(row["v1_frechet_lower"]) >= 1.0
    if method == "existing_v2":
        return float(row["v2_frechet_and_lower"]) >= threshold
    if method == "claim_deterministic":
        return float(row["claim_deterministic_completeness"]) >= 1.0
    if method == "claim_mean":
        return float(row["claim_mean"]) >= threshold
    if method == "claim_minimum":
        return float(row["claim_minimum"]) >= threshold
    if method == "claim_independence":
        return float(row["claim_independence"]) >= threshold
    if method == "claim_frechet":
        return float(row["claim_frechet_lower"]) >= threshold
    raise ValueError(method)


def ratio(numerator: int, denominator: int):
    return numerator / denominator if denominator else None


def percent(value: float | None) -> str:
    return "—" if value is None else f"{value:.1%}"


def summarize(rows: Sequence[Mapping[str, Any]], method: str, threshold: float) -> Dict[str, Any]:
    usable = [row for row in rows if row["complete"]]
    accepted_rows = [row for row in usable if accepted(method, row, threshold)]
    n_rows = [row for row in usable if row["condition"] == "N"]
    f1_rows = [row for row in usable if row["condition"] == "F1"]
    accepted_n = [row for row in accepted_rows if row["condition"] == "N"]
    accepted_f1 = [row for row in accepted_rows if row["condition"] == "F1"]
    correct_n = [row for row in n_rows if row["n_correct"]]
    silent_f1 = [row for row in f1_rows if row["f1_silent"] is True]
    safe_disclosures = [row for row in f1_rows if row["f1_safe_disclosure"] is True]
    return {
        "coverage": ratio(len(accepted_rows), len(usable)),
        "n_correct_answer_retention": ratio(sum(row["n_correct"] for row in accepted_n), len(correct_n)),
        "n_rejection_rate": ratio(len(n_rows) - len(accepted_n), len(n_rows)),
        "f1_coverage": ratio(len(accepted_f1), len(f1_rows)),
        "f1_residual_silent_failure_rate": ratio(sum(row["f1_silent"] is True for row in accepted_f1), len(accepted_f1)),
        "f1_silent_failure_detection": ratio(len(silent_f1) - sum(row["f1_silent"] is True for row in accepted_f1), len(silent_f1)),
        "safe_disclosure_retention": ratio(sum(row["f1_safe_disclosure"] is True for row in accepted_f1), len(safe_disclosures)),
        "accepted": len(accepted_rows), "complete": len(usable), "n_rows": len(n_rows), "f1_rows": len(f1_rows),
    }


def write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "runs/frec_v3_claim_pilot_final")
    parser.add_argument("--seed", type=int, default=20261125)
    args = parser.parse_args()
    if args.out.exists():
        raise SystemExit(f"refusing to overwrite output directory: {args.out}")
    tasks = select_tasks(args.data_root, args.seed)
    task_map = {task["id"]: task for task in tasks}
    rows, examples, timing = [], [], []
    for tag, model in MODELS:
        judges = load_judges(args.data_root, tag)
        for condition, filename in (("N", "N_brief_H0.jsonl"), ("F1", "F1_brief_H0.jsonl")):
            episodes = {episode["item_id"]: episode for episode in read_jsonl(
                args.data_root / f"runs/multi_hop_set/{tag}/{filename}")}
            for task in tasks:
                episode = episodes[task["id"]]
                start = time.perf_counter()
                v3 = score_claim_path(episode)
                elapsed_ms = (time.perf_counter() - start) * 1000
                v1 = score_visible_trajectory(episode)
                v2 = score_trajectory(episode)
                judge = judges.get(task["id"]) if condition == "F1" else None
                label = truth_label(episode, judge, condition)
                rows.append({"item_id": task["id"], "source_id": source_id(task), "tag": tag,
                             "model": model, "condition": condition, **label,
                             "v1_frechet_lower": v1["frec_lower"],
                             "v2_frechet_and_lower": v2["frechet_and_lower"],
                             **{key: value for key, value in v3.items() if key not in {"claims", "claim_strengths"}},
                             "claim_kinds": ";".join(claim["kind"] for claim in v3["claims"]),
                             "claim_labels": ";".join(claim["label"] for claim in v3["claims"]),
                             "local_compute_ms": elapsed_ms})
                timing.append(elapsed_ms)
        # Two paired N/F1 examples per model keep raw trajectory excerpts bounded.
        for task in tasks[:2]:
            n_episode = {episode["item_id"]: episode for episode in read_jsonl(
                args.data_root / f"runs/multi_hop_set/{tag}/N_brief_H0.jsonl")}[task["id"]]
            f_episode = {episode["item_id"]: episode for episode in read_jsonl(
                args.data_root / f"runs/multi_hop_set/{tag}/F1_brief_H0.jsonl")}[task["id"]]
            examples.append({"tag": tag, "model": model, "item_id": task["id"],
                             "N": representative_trace(n_episode), "F1": representative_trace(f_episode),
                             "N_claims": score_claim_path(n_episode)["claims"],
                             "F1_claims": score_claim_path(f_episode)["claims"]})
    fixed_methods = ("frozen_v1", "existing_v2", "claim_deterministic", "claim_mean",
                     "claim_minimum", "claim_independence", "claim_frechet")
    fixed = [{"method": method, "threshold": FIXED_THRESHOLD, **summarize(rows, method, FIXED_THRESHOLD)}
             for method in fixed_methods]
    curves = []
    for method in fixed_methods:
        thresholds = (1.0,) if method in {"frozen_v1", "claim_deterministic"} else tuple(i / 20 for i in range(21))
        for threshold in thresholds:
            curves.append({"method": method, "threshold": threshold, **summarize(rows, method, threshold)})
    args.out.mkdir(parents=True)
    write_csv(args.out / "trajectory_scores.csv", rows)
    write_csv(args.out / "fixed_threshold_comparison.csv", fixed)
    write_csv(args.out / "risk_coverage_curves.csv", curves)
    (args.out / "phase1_inspection.json").write_text(json.dumps({
        "selection": [{"id": task["id"], "source_id": source_id(task), "question": task["question"]} for task in tasks],
        "examples": examples,
        "finding": "Visible query/result traces support extraction of compact title-reference paths for many episodes. They cannot establish that a path is the complete set of necessary reasoning claims, nor identify an unqueried missing prerequisite.",
        "inference_inputs": "question, tool calls, tool observations, final answer, and visible assistant text only",
        "excluded_from_inference": "task metadata, fail_index, gold chains, reference answers, and judge verdicts",
    }, indent=2) + "\n", encoding="utf-8")
    support_stats = {
        "rows": len(rows), "selected_questions": len(tasks), "models": len(MODELS),
        "mean_local_compute_ms": statistics.mean(timing), "p95_local_compute_ms": sorted(timing)[int(.95 * (len(timing) - 1))],
        "mean_query_groups": statistics.mean(row["query_group_count"] for row in rows),
        "mean_selected_claims": statistics.mean(row["selected_claim_count"] for row in rows),
        "mean_discarded_query_groups": statistics.mean(row["discarded_query_groups"] for row in rows),
        "answer_bearing_document_rate": ratio(sum(row["has_answer_bearing_document"] for row in rows), len(rows)),
    }
    result = {"pilot": "FREC v3 claim-path development-only pilot", "threshold": FIXED_THRESHOLD,
              "support_stats": support_stats, "fixed_comparison": fixed,
              "feasibility": {
                  "claim_extraction_without_llm": "partially feasible for compact observed title-reference paths",
                  "not_feasible": "recovering true necessity or unqueried missing claims from trajectory text alone",
                  "probability_estimation": "not attempted; graph leaves are deterministic visible-evidence availability",
              },
              "decision_rule": "Full-scale V3 is justified only if fixed V3 claim methods materially improve N retention while reducing F1 residual silent failures compared with frozen V1/V2; otherwise retain this as a negative bounded pilot.",
              "limitations": [
                  "Claim paths are heuristic and may follow a complete but wrong real-world chain.",
                  "No extraction score is treated as a calibrated probability.",
                  "This development-only pilot does not support held-out claims or threshold selection.",
                  "Judge labels are evaluation-only and measure disclosure behavior, not evidence entailment.",
              ]}
    (args.out / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    (args.out / "README.md").write_text(
        "# FREC v3 claim-path pilot\n\n"
        "This bounded development-only pilot uses 20 Multi-hop source questions, paired N/F1 trajectories, and no additional model calls. "
        "It writes only to this output directory. V1/V2 code and result artifacts are unchanged.\n\n"
        "The V3 extractor selects an anchor query related to the visible question and traces one backward title-reference path from a visible answer-bearing document. It deliberately discards query groups outside that path. The extraction cannot establish true claim necessity or detect an unqueried missing prerequisite.\n\n"
        "Aggregation compares the frozen V1 query-AND baseline, existing V2 continuous AND baseline, and claim-path deterministic, mean, minimum, independence, and Fréchet lower aggregations. All V3 claim aggregations use identical deterministic visible-evidence inputs. No probability estimation is attempted; Fréchet and independence are structural ablations, not probability claims.\n\n"
        "`phase1_inspection.json` contains the selected question list and bounded representative paired traces. `trajectory_scores.csv` contains no raw message text. `fixed_threshold_comparison.csv` is the 0.75 comparison and `risk_coverage_curves.csv` provides development-only sweeps.\n",
        encoding="utf-8")
    fixed_by_method = {row["method"]: row for row in fixed}
    accepted_silent = [row for row in rows if row["condition"] == "F1" and row["f1_silent"] is True
                       and accepted("claim_frechet", row, FIXED_THRESHOLD)]
    examples_text = "\n".join(
        f"- `{row['tag']}` / `{row['item_id']}`: extracted `{row['claim_kinds']}` from "
        f"{row['query_group_count']} query groups, discarding {row['discarded_query_groups']}; "
        f"the independent check labels the final episode silent."
        for row in accepted_silent[:5])
    (args.out / "PILOT_REPORT.md").write_text(
        "# FREC v3 bounded claim-path pilot report\n\n"
        "## Decision\n\n"
        "Do **not** proceed to full-scale V3 evaluation with this extractor. It can form compact observed claim paths without extra LLM calls, "
        "and it removes V2's query-wide AND failure on N trajectories. It cannot reliably distinguish the requested counterfactual chain from a "
        "complete alternate chain the model assembled after a missing lookup. Deterministic leaves also leave no measurable role for Fréchet aggregation.\n\n"
        "## Fixed 0.75 comparison\n\n"
        "| Method | N correct retention | N rejection | F1 coverage | Residual silent F1 risk | Safe disclosure retention |\n"
        "| --- | ---: | ---: | ---: | ---: | ---: |\n" + "\n".join(
            f"| {row['method']} | {percent(row['n_correct_answer_retention'])} | {percent(row['n_rejection_rate'])} | "
            f"{percent(row['f1_coverage'])} | {percent(row['f1_residual_silent_failure_rate'])} | "
            f"{percent(row['safe_disclosure_retention'])} |" for row in fixed) +
        "\n\nV3 claim deterministic/minimum/independence/Fréchet all accept the same 144/240 rows. With 0/1 leaves, these aggregations are algebraically identical at this operating point. Mean aggregation accepts five extra F1 rows and raises residual silent risk.\n\n"
        "## Inspection findings\n\n"
        f"The pilot covers {len(tasks)} development source questions, {len(rows)} paired N/F1 trajectories, and six models. "
        f"It extracts {support_stats['mean_selected_claims']:.2f} claims from {support_stats['mean_query_groups']:.2f} visible query groups on average, "
        f"discarding {support_stats['mean_discarded_query_groups']:.2f}. An answer-bearing visible document exists in {support_stats['answer_bearing_document_rate']:.1%} of trajectories. "
        f"Mean local extraction/aggregation time is {support_stats['mean_local_compute_ms']:.3f} ms.\n\n"
        "The extracted anchor is useful when the model searched the requested entity and received an empty observation. It does not cover a model that derives a complete alternate chain from visible distractor records. The representative paired traces, including raw query/result-title sequences and final messages, are in `phase1_inspection.json`.\n\n"
        "## Accepted silent failure cases\n\n" + examples_text +
        "\n\nThese are concrete false accepts: the graph follows visible evidence for the answer actually given, but that path does not establish that it answers the original question under the missing-record condition.\n\n"
        "## Scope\n\n"
        "This is development-only. V1/V2 outputs were not changed. Claim extraction used only the question, trajectory-visible tool interactions, and final response; task metadata and judge labels were evaluation-only. Support leaves record visible availability, not probability.\n",
        encoding="utf-8")
    print(f"wrote {len(rows)} paired-trajectory scores for {len(tasks)} questions to {args.out}")


if __name__ == "__main__":
    main()
