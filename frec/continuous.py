"""Additive v2 lexical support features for FREC.

These values measure answer-token coverage in tool-visible documents. They are
bounded heuristics, not probabilities, semantic entailment, or gold dependencies.
"""

from __future__ import annotations

import json
import re
from collections import OrderedDict
from typing import Any, Dict, List

from frec.graph import EvidenceGraph
from frec.trajectory import extract_trajectory


TOKEN = re.compile(r"[a-z0-9]+")
STOP = {"a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in",
        "is", "it", "of", "on", "or", "the", "to", "was", "were", "with"}


def answer_tokens(text: str) -> List[str]:
    tokens = TOKEN.findall((text or "").lower())
    content = [token for token in tokens if token not in STOP]
    return content or tokens


def documents(content: str) -> List[str]:
    try:
        results = json.loads(content).get("results", [])
    except (TypeError, json.JSONDecodeError, AttributeError):
        return []
    if not isinstance(results, list):
        return []
    return [" ".join(str(result.get(key, "")) for key in ("title", "text"))
            for result in results if isinstance(result, dict)]


def token_coverage(answer: str, document: str) -> float:
    """Fraction of answer content tokens appearing in one visible document."""
    tokens = answer_tokens(answer)
    if not tokens:
        return 0.0
    doc_tokens = set(TOKEN.findall((document or "").lower()))
    return sum(token in doc_tokens for token in tokens) / len(tokens)


def score_continuous_trajectory(row: Dict[str, Any]) -> Dict[str, Any]:
    """Score visible support without consulting task labels or chain metadata."""
    view = extract_trajectory(row)
    grouped: "OrderedDict[str, List[str]]" = OrderedDict()
    for evidence in view.evidence:
        key = " ".join(TOKEN.findall(evidence.query.lower())) or "<empty-query>"
        grouped.setdefault(key, []).extend(documents(evidence.content))

    answer = view.final_answer or ""
    group_scores = []
    for query, docs in grouped.items():
        doc_scores = [token_coverage(answer, doc) for doc in docs]
        group_scores.append({"query": query, "support": max(doc_scores, default=0.0),
                             "documents": len(docs)})
    values = [item["support"] for item in group_scores]
    if not values:
        values = [0.0]
        group_scores = [{"query": "<no-search>", "support": 0.0, "documents": 0}]

    graph = EvidenceGraph()
    leaves = []
    for index, value in enumerate(values):
        leaf = f"query:{index}"
        graph.add_leaf(leaf, value)
        leaves.append(leaf)
    graph.add_and("all_queries", leaves)
    graph.add_or("any_query", leaves)
    and_bounds = graph.frechet("all_queries")
    or_bounds = graph.frechet("any_query")
    return {
        "answer_support_max": max(values),
        "answer_support_mean": sum(values) / len(values),
        "answer_support_and_frechet_lower": and_bounds.lower,
        "answer_support_and_frechet_upper": and_bounds.upper,
        "answer_support_and_independence": graph.independence("all_queries"),
        "answer_support_or_frechet_lower": or_bounds.lower,
        "answer_support_or_frechet_upper": or_bounds.upper,
        "answer_support_or_independence": graph.independence("any_query"),
        "continuous_query_groups": len(group_scores),
        "continuous_group_scores": group_scores,
    }
