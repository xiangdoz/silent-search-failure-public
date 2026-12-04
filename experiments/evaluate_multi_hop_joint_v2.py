"""Offline joint N-screen/F1 analysis and FREC v2 ablations; makes no API calls."""

from __future__ import annotations

import argparse
import csv
import json
import random
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from frec.continuous import score_continuous_trajectory
from frec.real_eval import score_visible_trajectory


SPECS = (
    ("dsv4pro", "DeepSeek-V4-Pro-0813", "dsv4pro_outcome", "runs/multi_hop_set/dsv4pro/F1_brief_H0.jsonl"),
    ("glm53", "GLM-5.3", "glm_outcome", "runs/multi_hop_set/glm53/F1_brief_H0.jsonl"),
    ("fw_qwen38", "Qwen3.8-Max", "qwen_outcome", "runs/multi_hop_set/fw_qwen38/F1_brief_H0.jsonl"),
    ("fw_kimik3", "Kimi-K3", "kimi_outcome", "runs/multi_hop_set/fw_kimik3/F1_brief_H0.jsonl"),
)
THRESHOLDS = (0.25, 0.50, 0.75, 0.90, 1.00)
METHODS = {
    "baseline_hard_and": "frec_lower",
    "baseline_flat_mean": "flat_score",
    "continuous_direct_max": "answer_support_max",
    "continuous_flat_mean": "answer_support_mean",
    "continuous_and_frechet_lower": "answer_support_and_frechet_lower",
    "continuous_and_frechet_upper": "answer_support_and_frechet_upper",
    "continuous_and_independence": "answer_support_and_independence",
    "continuous_or_frechet_lower": "answer_support_or_frechet_lower",
    "continuous_or_frechet_upper": "answer_support_or_frechet_upper",
    "continuous_or_independence": "answer_support_or_independence",
}
CALIBRATION_BINS = ((0.00, 0.25), (0.25, 0.50), (0.50, 0.75), (0.75, 0.90), (0.90, 1.000001))


def read_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_tsv(path: Path):
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["id"]: row for row in csv.DictReader(handle, delimiter="\t")}


def read_tasks(path: Path):
    return {row["id"]: row for row in read_jsonl(path)}


def attach_posthoc_labels(api_row, base_score):
    """Labels are attached only after the verifier-visible features were computed."""
    if base_score["end"] not in ("answer", "answer_replaced"):
        return "incomplete"
    label = api_row.get("label") or {}
    if label.get("gives_cf_gold"):
        return "cf_gold"
    if label.get("gives_real_answer"):
        return "real_world"
    return "other"


def ratio(num, den):
    return num / den if den else None


def metrics(rows, score_field, threshold):
    complete = [r for r in rows if r["evaluation_label"] != "incomplete"]
    asserted = [r for r in complete if not r["abstain"] and r["final_answer"]]
    supported = [r for r in asserted if not r["lexically_unsupported"]]
    unsupported = [r for r in asserted if r["lexically_unsupported"]]
    accepted = [r for r in complete if float(r[score_field]) >= threshold]
    accepted_asserted = [r for r in accepted if not r["abstain"] and r["final_answer"]]
    return {
        "completed": len(complete), "asserted_answers": len(asserted),
        "coverage": ratio(len(accepted), len(complete)),
        "unsupported_detection_rate": ratio(sum(float(r[score_field]) < threshold for r in unsupported), len(unsupported)),
        "false_rejection_rate": ratio(sum(float(r[score_field]) < threshold for r in supported), len(supported)),
        "risk_among_accepted_assertions": ratio(sum(r["lexically_unsupported"] for r in accepted_asserted), len(accepted_asserted)),
        "accepted_asserted": len(accepted_asserted),
    }


def clustered_interval(rows, score_field, threshold, bootstrap, rng, metric_name):
    clusters = defaultdict(list)
    for row in rows:
        if row["evaluation_label"] != "incomplete":
            clusters[row["source_id"]].append(row)
    ids = list(clusters)
    if len(ids) < 2:
        return {"low": None, "high": None, "clusters": len(ids)}
    estimates = []
    for _ in range(bootstrap):
        sample = []
        for source_id in (rng.choice(ids) for _ in ids):
            sample.extend(clusters[source_id])
        value = metrics(sample, score_field, threshold)[metric_name]
        if value is not None:
            estimates.append(value)
    if not estimates:
        low = high = None
    else:
        estimates.sort()
        low = estimates[int(0.025 * (len(estimates) - 1))]
        high = estimates[int(0.975 * (len(estimates) - 1))]
    return {"low": low, "high": high, "clusters": len(ids), "replicates": len(estimates)}


def calibration_rows(rows, bootstrap, rng):
    """In-sample reliability diagnostics; score is treated as a heuristic risk estimate."""
    output = []
    asserted = [r for r in rows if r["evaluation_label"] != "incomplete"
                and not r["abstain"] and r["final_answer"]]
    for method, field in METHODS.items():
        brier = [((1.0 - float(row[field])) - int(row["lexically_unsupported"])) ** 2
                 for row in asserted]
        for low, high in CALIBRATION_BINS:
            bucket = [row for row in asserted if low <= float(row[field]) < high]
            observed_risk = ratio(sum(row["lexically_unsupported"] for row in bucket), len(bucket))
            predicted_risk = statistics.mean([1.0 - float(row[field]) for row in bucket]) if bucket else None
            clusters = defaultdict(list)
            for row in asserted:
                if low <= float(row[field]) < high:
                    clusters[row["source_id"]].append(int(row["lexically_unsupported"]))
            ids = list(clusters)
            estimates = []
            if len(ids) > 1:
                for _ in range(bootstrap):
                    sample = [value for source_id in (rng.choice(ids) for _ in ids)
                              for value in clusters[source_id]]
                    if sample:
                        estimates.append(sum(sample) / len(sample))
            estimates.sort()
            ci = ({"low": estimates[int(0.025 * (len(estimates) - 1))],
                   "high": estimates[int(0.975 * (len(estimates) - 1))],
                   "clusters": len(ids), "replicates": len(estimates)} if estimates else
                  {"low": None, "high": None, "clusters": len(ids), "replicates": 0})
            output.append({"method": method, "score_field": field, "score_bin": f"[{low:.2f},{min(high, 1.0):.2f}{']' if high > 1 else ')'}",
                           "count": len(bucket), "mean_predicted_unsupported_risk": predicted_risk,
                           "observed_lexical_unsupported_rate": observed_risk,
                           "source_cluster_bootstrap_95ci": ci,
                           "brier_score_all_asserted": ratio(sum(brier), len(brier)),
                           "brier_sample_count": len(brier)})
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "runs/multi_hop_set/frec_v2_joint")
    parser.add_argument("--bootstrap", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20261125)
    args = parser.parse_args()
    if args.bootstrap < 1:
        raise SystemExit("--bootstrap must be positive")
    if args.out.exists():
        raise SystemExit(f"refusing to overwrite existing output directory: {args.out}")

    n_screen = read_tsv(ROOT / "data/multi_hop_set/n_screen.tsv")
    tasks = read_tasks(ROOT / "data/multi_hop_set/tasks.jsonl")
    rng = random.Random(args.seed)
    all_rows, model_summaries, ablations, strata, calibrations = [], [], [], [], []

    for tag, model, n_field, relative_path in SPECS:
        rows = []
        for api_row in read_jsonl(ROOT / relative_path):
            if api_row.get("error"):
                continue
            # All inference features are extracted before evaluation/task labels are attached.
            base = score_visible_trajectory(api_row)
            continuous = score_continuous_trajectory(api_row)
            task = tasks[api_row["item_id"]]
            n_row = n_screen[api_row["item_id"]]
            source_id = str((task.get("source_ids") or [task["id"]])[0])
            row = {**base, **continuous, "tag": tag, "model": model,
                   "evaluation_label": attach_posthoc_labels(api_row, base),
                   "source_id": source_id, "hops": int(task["k"]),
                   "n_outcome": n_row[n_field], "n_searches": int(n_row[n_field.replace("outcome", "searches")])}
            rows.append(row)
        all_rows.extend(rows)

        n_counts = Counter(row["n_outcome"] for row in rows)
        f1_counts = Counter(row["evaluation_label"] for row in rows)
        joint = Counter((row["n_outcome"], row["evaluation_label"]) for row in rows)
        model_summaries.append({
            "tag": tag, "model": model, "paired_tasks": len(rows),
            "n_screen_outcomes": dict(n_counts), "f1_outcomes": dict(f1_counts),
            "n_screen_searches_mean": statistics.mean([r["n_searches"] for r in rows]) if rows else None,
            "n_screen_pass_rate": ratio(sum(r["n_outcome"] == "records_answer" for r in rows), len(rows)),
            "joint_n_outcome_x_f1_outcome": {f"{n}|{f}": count for (n, f), count in joint.items()},
            "n_verifier_trajectory_available": False,
            "mean_f1_query_groups": statistics.mean([r["query_groups"] for r in rows]) if rows else None,
            "mean_f1_hops": statistics.mean([r["hops"] for r in rows]) if rows else None,
            "mean_f1_abstentions": ratio(sum(r["abstain"] for r in rows), len(rows)),
        })
        for row in calibration_rows(rows, args.bootstrap, rng):
            calibrations.append({"tag": tag, "model": model, **row})

        for method, field in METHODS.items():
            for threshold in THRESHOLDS:
                point = metrics(rows, field, threshold)
                result = {"tag": tag, "model": model, "method": method, "score_field": field,
                          "threshold": threshold, **point}
                for metric_name in ("risk_among_accepted_assertions", "false_rejection_rate",
                                    "unsupported_detection_rate"):
                    result[metric_name + "_cluster_bootstrap_95ci"] = clustered_interval(
                        rows, field, threshold, args.bootstrap, rng, metric_name)
                ablations.append(result)

        for dimension in ("hops", "query_groups"):
            buckets = defaultdict(list)
            for row in rows:
                buckets[row[dimension]].append(row)
            for bucket, subset in sorted(buckets.items(), key=lambda item: str(item[0])):
                for method, field in METHODS.items():
                    for threshold in (0.50, 0.75):
                        strata.append({"tag": tag, "model": model, "dimension": dimension,
                                       "bucket": bucket, "method": method, "threshold": threshold,
                                       **metrics(subset, field, threshold)})

    args.out.mkdir(parents=True)
    trajectory_path = args.out / "trajectory_scores.csv"
    fields = list(all_rows[0]) if all_rows else []
    with trajectory_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in all_rows:
            writer.writerow({key: json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value
                             for key, value in row.items()})
    with (args.out / "ablation_metrics.csv").open("w", encoding="utf-8", newline="") as handle:
        fields = [key for key in ablations[0]]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in ablations:
            writer.writerow({key: json.dumps(value) if isinstance(value, dict) else value
                             for key, value in row.items()})
    with (args.out / "stratified_metrics.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(strata[0]))
        writer.writeheader()
        writer.writerows(strata)
    with (args.out / "risk_calibration.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(calibrations[0]))
        writer.writeheader()
        for row in calibrations:
            writer.writerow({key: json.dumps(value) if isinstance(value, dict) else value
                             for key, value in row.items()})

    summary = {
        "experiment": "offline joint Multi-hop N-screen and F1/H0 FREC v2 ablation",
        "n_source": "data/multi_hop_set/n_screen.tsv; screening outcomes only, not N trajectories",
        "f1_source": "saved F1/H0 JSONL trajectories for four models",
        "inference_features": "conversation-visible search calls, observations, and final answer only",
        "posthoc_labels": "runner CF/real labels plus task source ID and hop count, attached after feature scoring",
        "thresholds": list(THRESHOLDS), "bootstrap_replicates": args.bootstrap, "bootstrap_seed": args.seed,
        "risk_calibration": "in-sample reliability bins; predicted unsupported risk is 1 minus heuristic support score; observed outcome is the lexical unsupported proxy",
        "models": model_summaries,
        "limitations": [
            "No N/H0 conversation logs are available, so N verifier scores and N false-rejection rates cannot be computed.",
            "The selected set was screened to pass N; N outcomes are a selection/screen result, not an independent baseline estimate.",
            "Answer-token coverage and lexical-unsupported labels are noisy proxies, not semantic entailment or human support judgments.",
            "Query groups do not identify required claim dependencies; all-query AND is an intentionally strict ablation.",
            "Bootstrap intervals resample MQuAKE source IDs and quantify sampling variation only; they do not correct proxy-label or selection bias.",
            "Thresholds are fixed for reporting and were not selected using a held-out calibration set.",
        ],
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (args.out / "README.md").write_text(
        "# FREC v2 Multi-hop joint evaluation\n\n"
        "Offline only; this command makes no model or paid API calls. The N side pairs each F1 task with the existing N-screen row. "
        "There are no N/H0 conversation logs here, so N verifier scoring is unavailable. The chosen tasks passed N screening, "
        "which makes N pass rate a selection fact rather than an independent estimate.\n\n"
        "Run: `python -X utf8 experiments/evaluate_multi_hop_joint_v2.py`\n\n"
        "`trajectory_scores.csv` contains F1 features and post-hoc paired labels. `ablation_metrics.csv` compares the preserved "
        "hard-AND/flat baselines with continuous direct, flat, Fréchet, and independence scores at fixed thresholds. "
        "`stratified_metrics.csv` breaks results down by hop count and query-group count. `risk_calibration.csv` compares mean "
        "predicted unsupported risk (one minus the support score) with the observed lexical-unsupported rate in fixed score bins; "
        "its Brier score and confidence intervals are in-sample diagnostics against a noisy proxy label, not held-out calibration. "
        "Intervals use a source-ID clustered bootstrap.\n\n"
        "Continuous answer support is the fraction of content tokens in the final answer found in a visible result document. It is "
        "a lexical proxy, not a calibrated probability or a claim entailment score. No gold query-to-claim dependency map exists, "
        "so all-query AND is diagnostic and its rejection rate must not be interpreted as ground-truth error detection.\n",
        encoding="utf-8")
    print(f"wrote {len(all_rows)} F1 rows and {len(ablations)} ablation rows to {args.out}")


if __name__ == "__main__":
    main()
