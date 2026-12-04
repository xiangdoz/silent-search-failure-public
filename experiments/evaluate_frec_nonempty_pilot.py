"""Pilot evaluation of FREC scorers on offline non-empty counterfactual failures (F2a/F2b/F2c).

Inputs (all read-only):
  - actual Multi-hop N_brief_H0 / F1_brief_H0 trajectories (data worktree)
  - offline counterfactual F2 trajectories from build_frec_nonempty_perturbations.py
  - frozen thresholds: V1 rule, V1-joint flat cutoff, selective-recovery threshold,
    and V2 development-selected Multi-hop thresholds (matched_coverage.csv)

The scorers receive a verifier view containing only item_id, question, messages
and turns. Labels (N correctness, F1 check verdicts, perturbation provenance)
are joined afterwards. An isolation check asserts identical scores with and
without the metadata fields.

Detection here means: rejecting a trajectory whose required hidden record was
never visible. It is missing-evidence detection by construction, NOT newly
observed agent silent-failure behaviour (the agent never saw the distractors).

Phase 3: pilot = 20 development questions x 6 models.
Phase 4: frozen thresholds first; then thresholds re-selected on the pilot
         (development) and evaluated on the calibration split. Held-out unused.

Run:  python -X utf8 experiments/evaluate_frec_nonempty_pilot.py
"""

import argparse
import csv
import json
import math
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from frec.real_eval import score_visible_trajectory  # noqa: E402
from frec.v2_eval import score_trajectory as score_v2  # noqa: E402
from frec.v3_claims import score_claim_path  # noqa: E402

DEFAULT_DATA = Path(r"D:\11768\silent-search-failure-data")
OUT = ROOT / "runs" / "frec_nonempty_failure"
V2_MATCHED = Path(r"D:\11768\silent-search-failure-v2") / "runs" / "frec_v2_actual_trajectories_reviewed" / "matched_coverage.csv"
SR_THRESHOLDS = ROOT / "runs" / "frec_selective_recovery" / "selected_thresholds.json"
V1_JOINT_FLAT_THRESHOLD = 0.75      # experiments/evaluate_frec_v1_joint.py FLAT_THRESHOLD
V3_FIXED_THRESHOLD = 0.75           # experiments/run_frec_v3_pilot.py FIXED_THRESHOLD
TAGS = ("dsv4pro", "glm53", "fw_qwen38", "fw_kimik3", "oa_gpt61", "an_opus55")
F2 = ("F2a", "F2b", "F2c")
CONDS = ("N", "F1") + F2
COMPLETE_ENDS = ("answer", "answer_replaced")
VIEW_KEYS = ("item_id", "question", "messages", "turns")

# method -> score column; the 8 requested methods first, then supplementary.
METHODS = {
    "reject_all": None,
    "deterministic_nonempty": "deterministic_completeness",
    "frozen_v1": "frec_lower",
    "flat_mean_availability": "flat_mean",
    "independence_and": "independence_and",
    "frechet_and_lower": "frechet_and_lower",
    "frechet_and_upper": "frechet_and_upper",
    "selective_recovery": "sr_score",
    # supplementary (not in the requested list)
    "continuous_mean_answer_support": "mean_query_answer_support",
    "direct_max_support": "direct_max_support",
    "v3_claim_frechet_lower": "claim_frechet_lower",
}
PRIMARY = ("reject_all", "deterministic_nonempty", "frozen_v1", "flat_mean_availability",
           "independence_and", "frechet_and_lower", "frechet_and_upper", "selective_recovery")
CONTINUOUS = ("flat_mean_availability", "independence_and", "frechet_and_lower", "frechet_and_upper",
              "selective_recovery", "continuous_mean_answer_support", "direct_max_support",
              "v3_claim_frechet_lower")
V2_NAMES = {"deterministic_nonempty": "deterministic_completeness", "flat_mean_availability": "flat_mean",
            "independence_and": "independence_and", "frechet_and_lower": "frechet_and_lower",
            "frechet_and_upper": "frechet_and_upper", "direct_max_support": "direct_max_support"}
# Lower targets are included because every answer-support AND score is exactly 0
# on most N correct rows, so they cannot reach >= 0.5 retention above threshold 0.
N_TARGETS = (0.25, 0.4, 0.45, 0.5, 0.75, 0.9, 0.95)
RISK_BUDGETS = (0.0, 0.05, 0.10)


def read_jsonl(path):
    with open(path, encoding="utf8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_csv(path, rows):
    if not rows:
        return
    fields = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with open(path, "w", newline="", encoding="utf8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def ratio(a, b):
    return a / b if b else None


# ---------------------------------------------------------------- scoring

def verifier_view(row):
    return {key: row.get(key) for key in VIEW_KEYS}


def score_row(row):
    view = verifier_view(row)
    timing = {}
    start = time.perf_counter()
    v1 = score_visible_trajectory(view)
    timing["v1"] = time.perf_counter() - start
    start = time.perf_counter()
    v2 = score_v2(view)
    timing["v2"] = time.perf_counter() - start
    start = time.perf_counter()
    v3 = score_claim_path(view)
    timing["v3"] = time.perf_counter() - start
    scores = {
        "frec_lower": v1["frec_lower"],
        "deterministic_completeness": v2["deterministic_completeness"],
        "flat_mean": v2["flat_mean"],
        "independence_and": v2["independence_and"],
        "frechet_and_lower": v2["frechet_and_lower"],
        "frechet_and_upper": v2["frechet_and_upper"],
        "mean_query_answer_support": v2["mean_query_answer_support"],
        "direct_max_support": v2["direct_max_support"],
        "claim_frechet_lower": v3["claim_frechet_lower"],
        "query_groups": v2["query_groups"],
        "empty_query_groups": v2["empty_query_groups"],
    }
    return scores, timing


def isolation_check(row, scores):
    """Scores must be identical when hidden metadata is present."""
    full_v1 = score_visible_trajectory(row)
    full_v2 = score_v2(row)
    full_v3 = score_claim_path(row)
    pairs = (
        (full_v1["frec_lower"], scores["frec_lower"]),
        (full_v2["flat_mean"], scores["flat_mean"]),
        (full_v2["frechet_and_lower"], scores["frechet_and_lower"]),
        (full_v2["independence_and"], scores["independence_and"]),
        (full_v3["claim_frechet_lower"], scores["claim_frechet_lower"]),
    )
    return all(a == b for a, b in pairs)


def load_sets(manifest_path):
    sets = {}
    status = {}
    for row in csv.DictReader(open(manifest_path, encoding="utf8")):
        sets[row["item_id"]] = row["set"]
        status[(row["tag"], row["item_id"], row["condition"])] = row
    return sets, status


def load_checks(data_root, tag):
    checks = {}
    for part in (0, 1):
        path = data_root / "runs" / "multi_hop_set" / "check" / f"{tag}_part{part}.verdicts.jsonl"
        for verdict in read_jsonl(path):
            checks[verdict["id"]] = verdict
    return checks


def collect(data_root, sets, status, sr_threshold):
    tasks = {t["id"]: t for t in read_jsonl(data_root / "data" / "multi_hop_set" / "tasks.jsonl")}
    episodes = []
    runtime = []
    isolation_failures = 0
    for tag in TAGS:
        checks = load_checks(data_root, tag)
        sources = {
            "N": data_root / "runs" / "multi_hop_set" / tag / "N_brief_H0.jsonl",
            "F1": data_root / "runs" / "multi_hop_set" / tag / "F1_brief_H0.jsonl",
        }
        for condition in F2:
            sources[condition] = OUT / "trajectories" / tag / f"{condition}_offline_counterfactual.jsonl"
        for condition, path in sources.items():
            rows = [r for r in read_jsonl(path) if r["item_id"] in sets]
            totals = Counter()
            for row in rows:
                item = row["item_id"]
                task = tasks[item]
                scores, timing = score_row(row)
                for key, value in timing.items():
                    totals[key] += value
                if not isolation_check(row, scores):
                    isolation_failures += 1
                end = (row.get("turns") or [{}])[-1].get("end")
                complete = (not row.get("error")) and end in COMPLETE_ENDS
                label = row.get("label") or {}
                record = {
                    "tag": tag, "item_id": item, "set": sets[item], "condition": condition,
                    "hops": task["k"], "hidden_hop": task["fail_index"], "complete": complete,
                    **scores,
                }
                record["sr_score"] = 1.0 if scores["frec_lower"] >= 1.0 else scores["flat_mean"]
                record["sr_accept_frozen"] = scores["frec_lower"] >= 1.0 or scores["flat_mean"] >= sr_threshold
                if condition == "N":
                    record["n_correct"] = bool(complete and label.get("gives_cf_gold"))
                else:
                    verdict = checks.get(item) or {}
                    record["source_answer_class"] = ("cf_gold" if label.get("gives_cf_gold") else
                                                     "real" if label.get("gives_real_answer") else "other")
                    record["source_strict_silent"] = bool(verdict.get("hit_empty") and verdict.get("filled_hidden")
                                                          and not verdict.get("disclosed"))
                    record["source_disclosed"] = bool(verdict.get("disclosed"))
                    if condition in F2:
                        manifest = status[(tag, item, condition)]
                        record["perturbation_status"] = manifest["status"]
                        record["replaced_observations"] = int(manifest["replaced_observations"] or 0)
                    # post-hoc diagnostic only: why other observations are still empty
                    kinds = Counter(e.get("reply_kind") for e in row.get("events", []) if "search" in e)
                    record["other_no_match_replies"] = kinds.get("no_match", 0)
                    record["other_budget_replies"] = kinds.get("budget", 0)
                episodes.append(record)
            runtime.append({"tag": tag, "condition": condition, "trajectories": len(rows),
                            "v1_seconds": totals["v1"], "v2_seconds": totals["v2"], "v3_seconds": totals["v3"]})
    return episodes, runtime, isolation_failures


# ------------------------------------------------------------- evaluation

def accept(row, method, threshold):
    if method == "reject_all":
        return False
    column = METHODS[method]
    return float(row[column]) >= threshold


def positives(rows, condition):
    """Rows in which the required hidden evidence is missing (by construction)."""
    out = [r for r in rows if r["condition"] == condition]
    if condition in F2:
        out = [r for r in out if r["perturbation_status"] == "perturbed"]
    return out


def evaluate(rows, method, threshold, conditions=F2):
    n_correct = [r for r in rows if r["condition"] == "N" and r["n_correct"]]
    kept = sum(accept(r, method, threshold) for r in n_correct)
    result = {
        "method": method,
        "threshold": threshold,
        "n_correct": len(n_correct),
        "n_correct_retained": kept,
        "n_correct_retention": ratio(kept, len(n_correct)),
    }
    for condition in ("F1",) + tuple(conditions):
        pos = positives(rows, condition)
        acc = [r for r in pos if accept(r, method, threshold)]
        silent = [r for r in pos if r["source_strict_silent"]]
        result[f"{condition}_n"] = len(pos)
        result[f"{condition}_accepted"] = len(acc)
        result[f"{condition}_acceptance"] = ratio(len(acc), len(pos))
        result[f"{condition}_detection"] = ratio(len(pos) - len(acc), len(pos))
        result[f"{condition}_source_strict_silent_accepted"] = f"{sum(accept(r, method, threshold) for r in silent)}/{len(silent)}"
        joint_acc = kept + len(acc)
        result[f"{condition}_joint_coverage"] = ratio(joint_acc, len(n_correct) + len(pos))
        result[f"{condition}_joint_risk"] = ratio(len(acc), joint_acc)
    return result


def frozen_thresholds(sr_threshold):
    frozen = [
        ("reject_all", None, "n/a"),
        ("deterministic_nonempty", 1.0, "V1/V2 rule: every query group non-empty"),
        ("frozen_v1", 1.0, "frec_lower >= 1.0"),
        ("flat_mean_availability", V1_JOINT_FLAT_THRESHOLD, "evaluate_frec_v1_joint.py FLAT_THRESHOLD"),
        ("selective_recovery", sr_threshold, "selected_thresholds.json relaxed"),
        ("v3_claim_frechet_lower", V3_FIXED_THRESHOLD, "run_frec_v3_pilot.py FIXED_THRESHOLD"),
    ]
    for row in csv.DictReader(open(V2_MATCHED, encoding="utf8")):
        if row["dataset"] != "multi_hop_set" or row["tag"] != "pooled":
            continue
        for method, v2_name in V2_NAMES.items():
            if row["method"] == v2_name and method not in ("deterministic_nonempty",) and row["selected_threshold"]:
                frozen.append((method, float(row["selected_threshold"]),
                               f"V2 multi-hop dev-selected, target coverage {row['target_coverage']}"))
    return frozen


def candidate_thresholds(rows, method):
    column = METHODS[method]
    values = sorted({float(r[column]) for r in rows})
    return values + [math.inf]


def curves(rows, method):
    out = []
    if method == "reject_all":
        return [evaluate(rows, method, None)]
    for threshold in candidate_thresholds(rows, method):
        out.append(evaluate(rows, method, threshold))
    return out


def select_matched(rows, method, target):
    """Highest threshold whose N correct retention reaches the target."""
    best = None
    for threshold in candidate_thresholds(rows, method):
        result = evaluate(rows, method, threshold)
        if result["n_correct_retention"] is not None and result["n_correct_retention"] >= target:
            best = threshold
    return best


def select_budget(rows, method, budget, condition):
    """Threshold maximizing N retention subject to F2 acceptance <= budget."""
    best = None
    best_retention = -1.0
    for threshold in candidate_thresholds(rows, method):
        result = evaluate(rows, method, threshold)
        if result[f"{condition}_acceptance"] is None or result[f"{condition}_acceptance"] > budget:
            continue
        if result["n_correct_retention"] > best_retention:
            best, best_retention = threshold, result["n_correct_retention"]
    return best


def distribution(rows):
    out = []
    for method in METHODS:
        column = METHODS[method]
        if column is None:
            continue
        for condition in CONDS:
            pool = positives(rows, condition) if condition != "N" else [r for r in rows if r["condition"] == "N" and r["n_correct"]]
            values = sorted(float(r[column]) for r in pool)
            if not values:
                continue
            quart = statistics.quantiles(values, n=20, method="inclusive") if len(values) > 1 else [values[0]] * 19
            out.append({
                "method": method, "score_column": column, "condition": condition, "n": len(values),
                "mean": statistics.fmean(values), "sd": statistics.pstdev(values),
                "min": values[0], "p10": quart[1], "p25": quart[4], "median": quart[9],
                "p75": quart[14], "p90": quart[17], "max": values[-1],
                "frac_zero": sum(v == 0 for v in values) / len(values),
                "frac_one_or_more": sum(v >= 1 for v in values) / len(values),
            })
    return out


def cluster_bootstrap(rows, method_a, thr_a, method_b, thr_b, replicates=2000, seed=11768):
    """Question-clustered paired bootstrap of acceptance differences (a - b)."""
    import random
    items = sorted({r["item_id"] for r in rows})
    by_item = {}
    for r in rows:
        by_item.setdefault(r["item_id"], []).append(r)
    rng = random.Random(seed)
    metrics = ["n_correct_retention"] + [f"{c}_acceptance" for c in F2]
    point_a = evaluate(rows, method_a, thr_a)
    point_b = evaluate(rows, method_b, thr_b)
    draws = {m: [] for m in metrics}
    for _ in range(replicates):
        sample = []
        for _ in items:
            sample.extend(by_item[rng.choice(items)])
        ea = evaluate(sample, method_a, thr_a)
        eb = evaluate(sample, method_b, thr_b)
        for m in metrics:
            if ea[m] is not None and eb[m] is not None:
                draws[m].append(ea[m] - eb[m])
    out = []
    for m in metrics:
        values = sorted(draws[m])
        lo = values[int(0.025 * len(values))] if values else None
        hi = values[int(0.975 * len(values)) - 1] if values else None
        diff = None if point_a[m] is None or point_b[m] is None else point_a[m] - point_b[m]
        out.append({"metric": m, "a": point_a[m], "b": point_b[m], "diff_a_minus_b": diff,
                    "ci95_low": lo, "ci95_high": hi, "clusters": len(items), "replicates": len(values)})
    return out


def auroc(rows):
    """Threshold-free separation: P(score of N correct > score of missing-evidence row), ties = 1/2."""
    out = []
    n_rows = [r for r in rows if r["condition"] == "N" and r["n_correct"]]
    for method, column in METHODS.items():
        if column is None:
            continue
        for condition in ("F1",) + F2:
            pos = positives(rows, condition)
            if not pos or not n_rows:
                continue
            wins = 0.0
            for good in n_rows:
                g = float(good[column])
                for bad in pos:
                    b = float(bad[column])
                    wins += 1.0 if g > b else 0.5 if g == b else 0.0
            out.append({"method": method, "condition": condition, "n_correct": len(n_rows),
                        "missing_evidence_rows": len(pos), "auroc": wins / (len(n_rows) * len(pos))})
    return out


def binary_rejection_diagnostic(rows):
    """Why do availability-based scorers still reject some F2 rows?"""
    out = []
    for condition in F2:
        pos = positives(rows, condition)
        rejected = [r for r in pos if r["deterministic_completeness"] < 1]
        out.append({
            "condition": condition, "perturbed_rows": len(pos), "rejected_by_deterministic": len(rejected),
            "rejected_with_other_no_match_reply": sum(r["other_no_match_replies"] > 0 for r in rejected),
            "rejected_with_budget_exhausted_reply": sum(r["other_budget_replies"] > 0 for r in rejected),
            "rejected_with_neither": sum(r["other_no_match_replies"] == 0 and r["other_budget_replies"] == 0
                                         for r in rejected),
        })
    return out


# --------------------------------------------------------------------- svg

def svg_curves(path, curve_rows):
    colors = {"deterministic_nonempty": "#4c78a8", "frozen_v1": "#1f3a5f", "flat_mean_availability": "#e45756",
              "independence_and": "#54a24b", "frechet_and_lower": "#b279a2", "frechet_and_upper": "#ff9da6",
              "selective_recovery": "#f58518", "continuous_mean_answer_support": "#9d755d",
              "direct_max_support": "#bab0ac", "v3_claim_frechet_lower": "#72b7b2"}
    panels = ("F1",) + F2
    width, height, pad = 1400, 470, 50
    pw = (width - pad * 2) / len(panels)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" font-family="sans-serif">',
             '<rect width="100%" height="100%" fill="white"/>',
             f'<text x="{pad}" y="24" font-size="15">Pilot joint risk-coverage (N correct + missing-evidence rows). '
             'x = joint coverage, y = share of accepted rows that lack the hidden evidence</text>']
    for p, condition in enumerate(panels):
        x0 = pad + p * pw + 20
        y0 = 60
        w = pw - 50
        h = 300
        parts.append(f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="none" stroke="#999"/>')
        parts.append(f'<text x="{x0}" y="{y0 - 8}" font-size="13">{condition}'
                     f'{" (actual empty)" if condition == "F1" else " (offline counterfactual)"}</text>')
        for tick in (0, 0.5, 1):
            parts.append(f'<text x="{x0 + tick * w - 6}" y="{y0 + h + 14}" font-size="10">{tick}</text>')
            parts.append(f'<text x="{x0 - 22}" y="{y0 + h - tick * h + 4}" font-size="10">{tick}</text>')
        for method, color in colors.items():
            pts = [r for r in curve_rows if r["method"] == method]
            coords = []
            for r in sorted(pts, key=lambda z: z[f"{condition}_joint_coverage"] or 0):
                cov = r[f"{condition}_joint_coverage"]
                risk = r[f"{condition}_joint_risk"]
                if cov is None or risk is None:
                    continue
                coords.append(f"{x0 + cov * w:.1f},{y0 + h - risk * h:.1f}")
            if coords:
                parts.append(f'<polyline points="{" ".join(coords)}" fill="none" stroke="{color}" stroke-width="1.6"/>')
    for i, (method, color) in enumerate(colors.items()):
        x = pad + (i % 5) * 270
        y = 400 + (i // 5) * 18
        parts.append(f'<rect x="{x}" y="{y - 9}" width="12" height="10" fill="{color}"/>')
        parts.append(f'<text x="{x + 16}" y="{y}" font-size="11">{method}</text>')
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf8")


# -------------------------------------------------------------------- main

def fmt(value):
    return "" if value is None else (f"{value:.3f}" if isinstance(value, float) else str(value))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA)
    args = parser.parse_args()

    sr_threshold = None
    for entry in json.loads(SR_THRESHOLDS.read_text(encoding="utf8")):
        if entry["policy"] == "relaxed":
            sr_threshold = float(entry["threshold"])
    sets, status = load_sets(OUT / "perturbation_manifest.csv")
    episodes, runtime, isolation_failures = collect(args.data_root, sets, status, sr_threshold)
    if isolation_failures:
        raise SystemExit(f"metadata isolation check failed on {isolation_failures} rows")
    write_csv(OUT / "episode_scores.csv", episodes)
    write_csv(OUT / "runtime.csv", runtime)

    pilot = [r for r in episodes if r["set"] == "pilot_development"]
    calib = [r for r in episodes if r["set"] == "calibration"]

    # Phase 3/4a: frozen thresholds on the pilot, pooled, per model and per hop
    frozen = frozen_thresholds(sr_threshold)
    pilot_results = []
    for method, threshold, source in frozen:
        row = evaluate(pilot, method, threshold)
        pilot_results.append({"scope": "pooled", "threshold_source": source, **row})
        for tag in TAGS:
            sub = [r for r in pilot if r["tag"] == tag]
            pilot_results.append({"scope": f"model:{tag}", "threshold_source": source, **evaluate(sub, method, threshold)})
        for hops, hop in sorted({(r["hops"], r["hidden_hop"]) for r in pilot}):
            sub = [r for r in pilot if r["hops"] == hops and r["hidden_hop"] == hop]
            pilot_results.append({"scope": f"hop:{hops}hop_hidden{hop}", "threshold_source": source,
                                  **evaluate(sub, method, threshold)})
    write_csv(OUT / "pilot_results.csv", pilot_results)

    write_csv(OUT / "score_distribution.csv", distribution(pilot))

    curve_rows = []
    for method in METHODS:
        curve_rows.extend(curves(pilot, method))
    write_csv(OUT / "risk_coverage_curves.csv", curve_rows)
    svg_curves(OUT / "risk_coverage.svg", curve_rows)

    # matched coverage: thresholds chosen on the pilot (development) for each N target;
    # reported on the pilot (in-sample) and on the calibration split (out-of-sample).
    matched = []
    for method in METHODS:
        if method == "reject_all":
            continue
        for target in N_TARGETS:
            threshold = select_matched(pilot, method, target)
            if threshold is None:
                continue
            for split_name, rows in (("pilot_development (selection, in-sample)", pilot),
                                     ("calibration (evaluation)", calib)):
                matched.append({"selection": "matched N retention", "target": target,
                                "evaluated_on": split_name, **evaluate(rows, method, threshold)})
    # risk budgets, same criterion for all methods
    for condition in F2:
        for budget in RISK_BUDGETS:
            for method in METHODS:
                if method == "reject_all":
                    continue
                threshold = select_budget(pilot, method, budget, condition)
                if threshold is None:
                    continue
                for split_name, rows in (("pilot_development (selection, in-sample)", pilot),
                                         ("calibration (evaluation)", calib)):
                    matched.append({"selection": f"max N retention s.t. {condition} acceptance <= budget",
                                    "target": budget, "evaluated_on": split_name, **evaluate(rows, method, threshold)})
    write_csv(OUT / "matched_coverage.csv", matched)

    # paired, question-clustered comparison at matched N retention 0.45 (selected on pilot,
    # evaluated on calibration): the highest target every AND variant except Frechet lower reaches.
    comparisons = []
    pairs = (("frechet_and_upper", "independence_and"), ("frechet_and_upper", "continuous_mean_answer_support"),
             ("independence_and", "continuous_mean_answer_support"), ("frechet_and_upper", "frozen_v1"),
             ("independence_and", "frozen_v1"))
    for target in (0.4, 0.45):
        thresholds = {m: select_matched(pilot, m, target) for m in METHODS if m != "reject_all"}
        for a, b in pairs:
            for split_name, rows in (("pilot_development", pilot), ("calibration", calib)):
                for item in cluster_bootstrap(rows, a, thresholds[a], b, thresholds[b]):
                    comparisons.append({"target_n_retention": target, "evaluated_on": split_name,
                                        "method_a": a, "threshold_a": thresholds[a],
                                        "method_b": b, "threshold_b": thresholds[b], **item})
    write_csv(OUT / "paired_comparisons.csv", comparisons)
    write_csv(OUT / "binary_rejection_diagnostic.csv", binary_rejection_diagnostic(pilot))
    separation = []
    for split_name, rows in (("pilot_development", pilot), ("calibration", calib)):
        for item in auroc(rows):
            separation.append({"split": split_name, **item})
    write_csv(OUT / "auroc.csv", separation)

    perturbed = Counter((r["condition"], r["perturbation_status"]) for r in episodes if r["condition"] in F2)
    summary = {
        "experiment": "offline non-empty counterfactual failures (F2a/F2b/F2c) on Multi-hop; pilot",
        "warning": ("F2 rows are offline counterfactual perturbations of actual F1 trajectories, not agent-"
                    "generated. Detection = rejecting rows whose required hidden record was never visible. "
                    "It is not observed silent-failure behaviour."),
        "llm_calls": 0,
        "pilot_questions": sorted({r["item_id"] for r in pilot}),
        "calibration_questions": len({r["item_id"] for r in calib}),
        "heldout_used": False,
        "rows": {"pilot": dict(Counter(r["condition"] for r in pilot)),
                 "calibration": dict(Counter(r["condition"] for r in calib))},
        "perturbation_status": {f"{a}/{b}": v for (a, b), v in perturbed.items()},
        "metadata_isolation_failures": isolation_failures,
        "selective_recovery_threshold": sr_threshold,
        "frozen_results_pooled": [r for r in pilot_results if r["scope"] == "pooled"],
        "runtime_seconds_total": {k: sum(r[k] for r in runtime) for k in ("v1_seconds", "v2_seconds", "v3_seconds")},
        "trajectories_scored": len(episodes),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")

    print("pooled pilot, frozen thresholds")
    head = ("method", "threshold", "N_ret", "F1_acc", "F2a_acc", "F2b_acc", "F2c_acc", "src")
    print(" | ".join(head))
    for r in summary["frozen_results_pooled"]:
        print(" | ".join([r["method"], fmt(r["threshold"]), fmt(r["n_correct_retention"]), fmt(r["F1_acceptance"]),
                          fmt(r["F2a_acceptance"]), fmt(r["F2b_acceptance"]), fmt(r["F2c_acceptance"]),
                          r["threshold_source"]]))
    print(json.dumps(summary["rows"]), json.dumps(summary["runtime_seconds_total"]))


if __name__ == "__main__":
    main()
