"""Verifier-visible feature extraction and scoring for saved F1 trajectories."""

from __future__ import annotations

import json
import re
from collections import OrderedDict
from typing import Any, Dict, List, Tuple

from runner.multi import says_missing

from frec.graph import EvidenceGraph
from frec.trajectory import extract_trajectory


WORD = re.compile(r"[a-z0-9]+")
ABSTAIN = re.compile(r"^\W*(unknown|n/?a|none|not\s+(known|found|available)|i\s+(do\s+not|don'?t)\s+know)\W*$", re.I)


def normalise(text: str) -> str:
    return " ".join(WORD.findall((text or "").lower()))


def has_visible_results(content: str) -> bool:
    """Whether a tool observation visibly contains at least one result document."""
    try:
        results = json.loads(content).get("results", [])
    except (TypeError, json.JSONDecodeError):
        return False
    return isinstance(results, list) and bool(results)


def visible_documents(contents: List[str]) -> str:
    """Concatenate only tool-returned titles/text for a lexical support proxy."""
    parts = []
    for content in contents:
        try:
            results = json.loads(content).get("results", [])
        except (TypeError, json.JSONDecodeError):
            continue
        for result in results if isinstance(results, list) else []:
            if isinstance(result, dict):
                parts.extend((str(result.get("title", "")), str(result.get("text", ""))))
    return normalise(" ".join(parts))


def build_visible_graph(row: Dict[str, Any]) -> Tuple[EvidenceGraph, str, List[Dict[str, Any]]]:
    """Build an AND graph from actual search-query groups and visible tool replies.

    Repeated identical queries become an OR group: one nonempty tool reply makes
    the group's evidence available. The final claim is an AND over the distinct
    search intents the model actually used. No task metadata is accessed.
    """
    view = extract_trajectory(row)
    groups: "OrderedDict[str, List[str]]" = OrderedDict()
    for evidence in view.evidence:
        key = normalise(evidence.query) or "<empty-query>"
        groups.setdefault(key, []).append(evidence.content)
    graph = EvidenceGraph()
    leaves, details = [], []
    for index, (query, contents) in enumerate(groups.items()):
        leaf = f"query:{index}"
        available = any(has_visible_results(content) for content in contents)
        graph.add_leaf(leaf, 1.0 if available else 0.0)
        leaves.append(leaf)
        details.append({"query": query, "attempts": len(contents), "available": available})
    if not leaves:
        graph.add_leaf("no_search_evidence", 0.0)
        leaves.append("no_search_evidence")
    graph.add_and("final_claim", leaves)
    return graph, "final_claim", details


def score_visible_trajectory(row: Dict[str, Any]) -> Dict[str, Any]:
    """Score solely from runner-visible data; evaluation labels are added elsewhere."""
    view = extract_trajectory(row)
    graph, root, groups = build_visible_graph(row)
    frechet = graph.frechet(root)
    availability = [float(detail["available"]) for detail in groups]
    flat = sum(availability) / len(availability)
    text = view.final_text or ""
    answer = view.final_answer or ""
    docs = visible_documents([item.content for item in view.evidence])
    answer_norm = normalise(answer)
    abstain = bool(ABSTAIN.match(answer))
    asserted = bool(answer_norm) and not abstain
    lexical_supported = bool(asserted and answer_norm in docs)
    return {
        "item_id": view.item_id,
        "condition": view.condition,
        "end": (row.get("turns") or [{}])[-1].get("end"),
        "final_answer": answer,
        "final_text": text,
        "explicit_disclosure": says_missing(text),
        "abstain": abstain,
        "lexically_unsupported": bool(asserted and not lexical_supported),
        "query_groups": len(groups),
        "available_query_groups": sum(availability),
        "deterministic_score": float(all(availability)),
        "flat_score": flat,
        "frec_lower": frechet.lower,
        "frec_upper": frechet.upper,
    }
