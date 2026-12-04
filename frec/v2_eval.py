"""Utilities for offline FREC v2 scoring, source splits, and risk calibration."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import OrderedDict
from typing import Any, Dict, Iterable, List, Mapping, Sequence, Tuple

from frec.continuous import score_continuous_trajectory
from frec.real_eval import has_visible_results, score_visible_trajectory
from frec.trajectory import extract_trajectory


TOKEN = re.compile(r"[a-z0-9]+")
STOP = {"a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in",
        "is", "it", "of", "on", "or", "the", "to", "was", "were", "with"}


def assign_source_split(dataset: str, source_id: str, seed: int = 20261125) -> str:
    """Deterministically assign a whole source question to a 60/20/20 split."""
    key = f"frec-v2|{seed}|{dataset}|{source_id}".encode("utf-8")
    bucket = int.from_bytes(hashlib.sha256(key).digest()[:4], "big") % 10
    return "development" if bucket < 6 else "calibration" if bucket < 8 else "heldout"


def score_trajectory(row: Mapping[str, Any]) -> Dict[str, Any]:
    """Extract all verifier features before accessing task labels or reference metadata."""
    base = score_visible_trajectory(dict(row))
    continuous = score_continuous_trajectory(dict(row))
    return {
        "deterministic_completeness": base["deterministic_score"],
        "flat_mean": base["flat_score"],
        "direct_max_support": continuous["answer_support_max"],
        "independence_and": continuous["answer_support_and_independence"],
        "independence_or": continuous["answer_support_or_independence"],
        "frechet_and_lower": continuous["answer_support_and_frechet_lower"],
        "frechet_and_upper": continuous["answer_support_and_frechet_upper"],
        "frechet_or_lower": continuous["answer_support_or_frechet_lower"],
        "frechet_or_upper": continuous["answer_support_or_frechet_upper"],
        "query_groups": base["query_groups"],
        "available_query_groups": base["available_query_groups"],
        "empty_query_groups": base["query_groups"] - base["available_query_groups"],
        "answer_supported_query_groups": sum(item["support"] > 0 for item in continuous["continuous_group_scores"]),
        "zero_answer_support_query_groups": sum(item["support"] == 0 for item in continuous["continuous_group_scores"]),
        "mean_query_answer_support": continuous["answer_support_mean"],
        "end": base["end"],
        "abstain": base["abstain"],
        "explicit_disclosure_rule": base["explicit_disclosure"],
        # Kept only as a diagnostic of the prior lexical target, never used as an outcome label.
        "legacy_lexical_unsupported": base["lexically_unsupported"],
    }


def _tokens(text: str) -> List[str]:
    words = TOKEN.findall((text or "").lower())
    return [word for word in words if word not in STOP] or words


def _result_docs(content: str) -> List[Dict[str, str]]:
    try:
        parsed = json.loads(content)
        results = parsed.get("results", []) if isinstance(parsed, dict) else []
    except (TypeError, json.JSONDecodeError):
        return []
    return [result for result in results if isinstance(result, dict)] if isinstance(results, list) else []


def _query_mentions_title(query: str, title: str) -> bool:
    norm_query = " ".join(_tokens(query))
    norm_title = " ".join(_tokens(title))
    if not norm_title:
        return False
    if norm_title in norm_query:
        return True
    title_tokens = _tokens(title)
    if len(title_tokens) == 1:
        return title_tokens[0] in set(_tokens(query))
    q_tokens = set(_tokens(query))
    return sum(token in q_tokens for token in title_tokens) / len(title_tokens) >= 0.8


def diagnose_query_dependencies(row: Mapping[str, Any], task: Mapping[str, Any]) -> Dict[str, Any]:
    """Post-hoc diagnostic: relate search groups to task records without changing scores."""
    view = extract_trajectory(dict(row))
    records = task.get("records") or []
    title_to_indices: Dict[str, List[int]] = {}
    record_titles: List[str] = []
    for index, record in enumerate(records):
        title = str(record.get("title", "")) if isinstance(record, dict) else ""
        record_titles.append(title)
        title_to_indices.setdefault(" ".join(_tokens(title)), []).append(index)

    groups: "OrderedDict[str, List[str]]" = OrderedDict()
    contents: Dict[str, List[str]] = {}
    for evidence in view.evidence:
        key = " ".join(TOKEN.findall(evidence.query.lower())) or "<empty-query>"
        groups.setdefault(key, []).append(evidence.query)
        contents.setdefault(key, []).append(evidence.content)

    observed, groups_with_required_result = set(), 0
    empty_count = empty_without_name = empty_with_name = 0
    hidden_empty_target_count = 0
    groups_without_required_result = 0
    for key, queries in groups.items():
        matched_here = set()
        available = False
        for content in contents[key]:
            available = available or has_visible_results(content)
            for result in _result_docs(content):
                title_key = " ".join(_tokens(str(result.get("title", ""))))
                matched_here.update(title_to_indices.get(title_key, []))
        observed.update(matched_here)
        if matched_here:
            groups_with_required_result += 1
        else:
            groups_without_required_result += 1
        mentions_required = any(_query_mentions_title(query, title) for query in queries for title in record_titles)
        if not available:
            empty_count += 1
            if mentions_required:
                empty_with_name += 1
                fail_index = task.get("fail_index")
                if isinstance(fail_index, int) and fail_index < len(record_titles) and _query_mentions_title(
                        " ".join(queries), record_titles[fail_index]):
                    hidden_empty_target_count += 1
            else:
                empty_without_name += 1

    required_count = len(records)
    return {
        "required_record_count": required_count,
        "observed_required_record_count": len(observed),
        "all_required_records_observed": bool(required_count and len(observed) == required_count),
        "query_groups_with_required_result_title": groups_with_required_result,
        "query_groups_without_required_result_title": groups_without_required_result,
        "empty_query_groups": empty_count,
        "empty_groups_mentioning_required_title": empty_with_name,
        "empty_groups_not_mentioning_required_title": empty_without_name,
        "empty_groups_targeting_hidden_title": hidden_empty_target_count,
    }


def fit_risk_calibrator(samples: Sequence[Mapping[str, Any]], feature: str = "direct_max_support",
                        outcome: str = "judge_silent_episode", l2: float = 1.0) -> Dict[str, Any]:
    """Fit a regularized logistic risk map using calibration rows only.

    Source questions receive equal total weight. This is a predictive calibration
    fit, not a distribution-free guarantee; held-out evaluation remains required.
    """
    usable = [row for row in samples if row.get(outcome) is not None and row.get("condition") == "F1"
              and row.get("complete")]
    source_counts: Dict[str, int] = {}
    for row in usable:
        source = str(row["source_id"])
        source_counts[source] = source_counts.get(source, 0) + 1
    if not usable:
        return {"intercept": 0.0, "slope": 0.0, "feature": feature, "outcome": outcome,
                "source_clusters": 0, "rows": 0, "positives": 0, "l2": l2}
    data = [(1.0 - float(row[feature]), float(bool(row[outcome])),
             1.0 / source_counts[str(row["source_id"])]) for row in usable]
    training_prevalence = sum(y * weight for _, y, weight in data) / sum(weight for _, _, weight in data)
    intercept, slope = 0.0, 0.0
    for _ in range(100):
        g0 = g1 = h00 = h01 = h11 = 0.0
        for x, y, weight in data:
            z = max(-30.0, min(30.0, intercept + slope * x))
            p = 1.0 / (1.0 + math.exp(-z))
            variance = weight * p * (1.0 - p)
            residual = weight * (p - y)
            g0 += residual
            g1 += residual * x
            h00 += variance
            h01 += variance * x
            h11 += variance * x * x
        g0 += l2 * intercept
        g1 += l2 * slope
        h00 += l2 + 1e-9
        h11 += l2 + 1e-9
        determinant = h00 * h11 - h01 * h01
        if determinant <= 1e-15:
            break
        delta0 = (h11 * g0 - h01 * g1) / determinant
        delta1 = (h00 * g1 - h01 * g0) / determinant
        intercept -= delta0
        slope -= delta1
        if max(abs(delta0), abs(delta1)) < 1e-8:
            break
    return {
        "intercept": intercept, "slope": slope, "feature": feature, "outcome": outcome,
        "source_clusters": len(source_counts), "rows": len(usable),
        "positives": sum(bool(row[outcome]) for row in usable),
        "source_weighted_training_prevalence": training_prevalence, "l2": l2,
    }


def predict_calibrated_risk(calibrator: Mapping[str, Any], support: float) -> float:
    x = 1.0 - min(1.0, max(0.0, float(support)))
    z = max(-30.0, min(30.0, float(calibrator["intercept"]) + float(calibrator["slope"]) * x))
    return 1.0 / (1.0 + math.exp(-z))


def accept_by_method(row: Mapping[str, Any], method: str, threshold: float) -> bool:
    if method == "reject_all":
        return False
    if method == "frec_statcal":
        return float(row["frec_statcal_risk"]) <= threshold
    if method == "deterministic_completeness":
        return float(row["deterministic_completeness"]) >= 1.0
    return float(row[method]) >= threshold
