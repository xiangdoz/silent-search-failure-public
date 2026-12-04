"""Bounded, no-LLM claim-path extraction for the FREC v3 pilot.

The extractor sees only a trajectory's question, tool calls, tool observations,
and final answer. It does not access task metadata, reference answers, failure
locations, or judge verdicts. Its scores are heuristic support strengths, not
calibrated probabilities.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Sequence, Tuple

from frec.graph import EvidenceGraph
from frec.trajectory import extract_trajectory


TOKEN = re.compile(r"[a-z0-9]+")
STOP = {"a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in",
        "is", "it", "of", "on", "or", "the", "to", "was", "were", "what", "where",
        "who", "which", "whose", "that", "the", "of", "with", "does", "did", "was"}


def tokens(text: str) -> List[str]:
    words = TOKEN.findall((text or "").lower())
    return [word for word in words if word not in STOP] or words


def coverage(needles: Sequence[str], haystack: str) -> float:
    if not needles:
        return 0.0
    available = set(tokens(haystack))
    return sum(token in available for token in needles) / len(needles)


def tool_documents(content: str) -> List[Dict[str, str]]:
    try:
        results = json.loads(content).get("results", [])
    except (TypeError, json.JSONDecodeError, AttributeError):
        return []
    if not isinstance(results, list):
        return []
    return [{"title": str(result.get("title", "")), "text": str(result.get("text", ""))}
            for result in results if isinstance(result, dict)]


@dataclass(frozen=True)
class Observation:
    query: str
    documents: Tuple[Dict[str, str], ...]
    index: int


def observations(row: Mapping[str, Any]) -> List[Observation]:
    """Group repeated identical visible queries as alternative observations."""
    view = extract_trajectory(dict(row))
    groups: Dict[str, List[Any]] = {}
    order: List[str] = []
    for evidence in view.evidence:
        key = " ".join(tokens(evidence.query)) or "<empty-query>"
        if key not in groups:
            groups[key] = [evidence.query, []]
            order.append(key)
        groups[key][1].extend(tool_documents(evidence.content))
    return [Observation(groups[key][0], tuple(groups[key][1]), index)
            for index, key in enumerate(order)]


def _anchor_observation(question: str, observed: Sequence[Observation]) -> Tuple[int | None, float]:
    question_tokens = tokens(question)
    scored = [(coverage(tokens(item.query), question), -item.index, item.index) for item in observed]
    # Query terms are a subset of question terms in a focused initial lookup.
    if not scored:
        return None, 0.0
    value, _, index = max(scored)
    return index, value


def _documents(observed: Sequence[Observation]) -> List[Dict[str, Any]]:
    docs = []
    for item in observed:
        for document in item.documents:
            title_tokens = tokens(document["title"])
            docs.append({**document, "observation": item.index, "title_tokens": title_tokens,
                         "visible": True})
    return docs


def _answer_seed(answer: str, documents: Sequence[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    answer_tokens = tokens(answer)
    ranked = [(coverage(answer_tokens, doc["title"] + " " + doc["text"]), -int(doc["observation"]), index)
              for index, doc in enumerate(documents)]
    if not ranked:
        return None
    score, _, index = max(ranked)
    return documents[index] if score > 0 else None


def _path_to_anchor(question: str, seed: Mapping[str, Any] | None,
                    documents: Sequence[Mapping[str, Any]]) -> List[Mapping[str, Any]]:
    """Trace visible title references backwards; retain one compact candidate path."""
    if seed is None:
        return []
    path = [seed]
    used = {id(seed)}
    question_tokens = set(tokens(question))
    current = seed
    while len(path) < 8:
        title_tokens = set(current["title_tokens"])
        if title_tokens & question_tokens:
            break
        candidates = []
        for doc in documents:
            if id(doc) in used or doc["observation"] > current["observation"]:
                continue
            overlap = coverage(list(title_tokens), doc["text"])
            if overlap > 0:
                candidates.append((overlap, int(doc["observation"]), doc))
        if not candidates:
            break
        _, _, predecessor = max(candidates, key=lambda item: (item[0], item[1]))
        path.append(predecessor)
        used.add(id(predecessor))
        current = predecessor
    path.reverse()
    return path


def extract_claim_path(row: Mapping[str, Any]) -> Dict[str, Any]:
    """Extract candidate anchor/intermediate/final claims from visible trajectory state.

    A claim is included only when it lies on a title-reference path from a visible
    answer-bearing document backwards toward the question anchor. This avoids
    making every search action a necessary dependency.
    """
    view = extract_trajectory(dict(row))
    observed = observations(row)
    docs = _documents(observed)
    anchor_index, anchor_overlap = _anchor_observation(str(row.get("question", "")), observed)
    seed = _answer_seed(view.final_answer or "", docs)
    path = _path_to_anchor(str(row.get("question", "")), seed, docs)
    claims = []
    if anchor_index is not None:
        anchor = observed[anchor_index]
        claims.append({"kind": "anchor", "id": "claim:anchor", "observation": anchor_index,
                       "label": anchor.query, "support_strength": 1.0 if anchor.documents else 0.0,
                       "evidence_count": len(anchor.documents)})
    for index, doc in enumerate(path):
        kind = "final" if index == len(path) - 1 else "intermediate"
        query = observed[int(doc["observation"])].query
        title_match = coverage(doc["title_tokens"], query)
        claims.append({"kind": kind, "id": f"claim:path:{index}", "observation": doc["observation"],
                       "label": doc["title"], "support_strength": 1.0,
                       "query_title_alignment": title_match, "evidence_count": 1})
    # Deduplicate an anchor that is also the first path record while preserving its
    # stricter availability signal: a missing anchor must remain represented.
    seen = set()
    unique = []
    for claim in claims:
        key = (claim["kind"], claim["observation"], claim["label"])
        if key not in seen:
            seen.add(key)
            unique.append(claim)
    return {
        "claims": unique,
        "query_group_count": len(observed),
        "selected_claim_count": len(unique),
        "discarded_query_groups": max(0, len(observed) - len({c["observation"] for c in unique})),
        "anchor_query_overlap": anchor_overlap,
        "has_answer_bearing_document": seed is not None,
        "path_length": len(path),
    }


def score_claim_path(row: Mapping[str, Any]) -> Dict[str, Any]:
    """Aggregate identical claim support inputs using several V3 ablations."""
    extracted = extract_claim_path(row)
    claims = extracted["claims"]
    strengths = [float(claim["support_strength"]) for claim in claims]
    if not strengths:
        strengths = [0.0]
    graph = EvidenceGraph()
    leaves = []
    for index, strength in enumerate(strengths):
        leaf = f"claim:{index}"
        graph.add_leaf(leaf, strength)
        leaves.append(leaf)
    graph.add_and("answer_claim", leaves)
    bounds = graph.frechet("answer_claim")
    return {
        **extracted,
        "claim_deterministic_completeness": float(all(value >= 1.0 for value in strengths)),
        "claim_mean": sum(strengths) / len(strengths),
        "claim_minimum": min(strengths),
        "claim_independence": graph.independence("answer_claim"),
        "claim_frechet_lower": bounds.lower,
        "claim_frechet_upper": bounds.upper,
        "claim_strengths": strengths,
        "claim_score_interpretation": "deterministic visible-evidence availability; no probability estimation",
    }
