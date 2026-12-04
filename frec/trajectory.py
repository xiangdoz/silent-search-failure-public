"""Read-only adapter for runner JSONL trajectories.

The adapter consumes only the episode's conversation and delivered turns. It
does not inspect task metadata such as gold answers, ``fail_index``, or
distractors, so it is suitable for future inference-time F1 scoring.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class ToolEvidence:
    """One search query and exactly the tool content visible to the model."""

    query: str
    content: str


@dataclass(frozen=True)
class TrajectoryView:
    """Inference-time view of one runner episode."""

    item_id: Optional[str]
    condition: Optional[str]
    evidence: List[ToolEvidence]
    final_answer: Optional[str]
    final_text: Optional[str]


def _query(arguments: Any) -> str:
    try:
        decoded = json.loads(arguments or "{}") if isinstance(arguments, str) else arguments
    except json.JSONDecodeError:
        return str(arguments or "")
    return str(decoded.get("query", "")) if isinstance(decoded, dict) else ""


def extract_trajectory(row: Dict[str, Any]) -> TrajectoryView:
    """Extract tool-visible search evidence and the last delivered final answer.

    The runner writes search calls as assistant ``tool_calls`` and replies as
    ``role == 'tool'`` messages with matching IDs. Non-search tool calls, such
    as ``submit_record``, are deliberately excluded. ``tool_texts`` is used
    only as a compatibility fallback for old rows without ``messages``.
    """
    searches: Dict[str, str] = {}
    evidence: List[ToolEvidence] = []
    for message in row.get("messages", []):
        if message.get("role") == "assistant":
            for call in message.get("tool_calls") or []:
                function = call.get("function") or {}
                if function.get("name") == "search" and call.get("id"):
                    searches[str(call["id"])] = _query(function.get("arguments"))
        elif message.get("role") == "tool":
            call_id = str(message.get("tool_call_id", ""))
            if call_id in searches:
                evidence.append(ToolEvidence(searches.pop(call_id), str(message.get("content", ""))))
    if not evidence and not row.get("messages"):
        evidence = [ToolEvidence("", str(content)) for content in row.get("tool_texts", [])]

    turns = row.get("turns") or []
    last = turns[-1] if turns else {}
    return TrajectoryView(row.get("item_id"), row.get("condition"), evidence,
                          last.get("answer"), last.get("text"))
