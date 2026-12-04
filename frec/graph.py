"""Small, dependency-free evidence graphs with Fréchet-bound propagation.

Leaves hold marginal support probabilities.  AND means every child is required;
OR means that any child can support the claim.  Because dependence is unknown,
the default evaluation returns sharp Fréchet lower and upper bounds rather than
assuming independent evidence.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Iterable, Optional, Tuple


class GraphError(ValueError):
    """Raised when an evidence graph is malformed."""


@dataclass(frozen=True)
class Score:
    """Inclusive lower and upper probability bounds for a graph node."""

    lower: float
    upper: float

    def __post_init__(self) -> None:
        if not (0.0 <= self.lower <= self.upper <= 1.0):
            raise GraphError(f"invalid score interval [{self.lower}, {self.upper}]")


@dataclass(frozen=True)
class _Node:
    kind: str
    children: Tuple[str, ...] = ()
    marginal: Optional[float] = None
    present: bool = True


class EvidenceGraph:
    """A directed acyclic graph of evidence leaves and AND/OR claims."""

    def __init__(self) -> None:
        self._nodes: Dict[str, _Node] = {}

    @property
    def nodes(self) -> Dict[str, _Node]:
        """Read-only-by-convention map used by experiment diagnostics."""
        return dict(self._nodes)

    def add_leaf(self, node_id: str, marginal: float = 1.0, *, present: bool = True) -> None:
        self._add(node_id, _Node("leaf", marginal=self._probability(marginal), present=present))

    def add_and(self, node_id: str, children: Iterable[str]) -> None:
        self._add_compound(node_id, "and", children)

    def add_or(self, node_id: str, children: Iterable[str]) -> None:
        self._add_compound(node_id, "or", children)

    def with_leaf_presence(self, node_id: str, present: bool) -> "EvidenceGraph":
        """Return a copy with one evidence leaf marked present or missing."""
        node = self._nodes.get(node_id)
        if node is None or node.kind != "leaf":
            raise GraphError(f"{node_id!r} is not an evidence leaf")
        clone = EvidenceGraph()
        clone._nodes = dict(self._nodes)
        clone._nodes[node_id] = _Node("leaf", marginal=node.marginal, present=present)
        return clone

    def validate(self, root: str) -> None:
        if root not in self._nodes:
            raise GraphError(f"unknown root {root!r}")
        visiting, visited = set(), set()

        def walk(node_id: str) -> None:
            if node_id in visiting:
                raise GraphError(f"cycle detected at {node_id!r}")
            if node_id in visited:
                return
            node = self._nodes.get(node_id)
            if node is None:
                raise GraphError(f"unknown child {node_id!r}")
            visiting.add(node_id)
            for child in node.children:
                walk(child)
            visiting.remove(node_id)
            visited.add(node_id)

        walk(root)

    def frechet(self, root: str) -> Score:
        """Evaluate ``root`` using distribution-free Fréchet bounds."""
        return self._evaluate(root, independent=False)

    def independence(self, root: str) -> float:
        """Evaluate ``root`` under the explicitly optional independence assumption."""
        score = self._evaluate(root, independent=True)
        return score.lower

    def _evaluate(self, root: str, *, independent: bool) -> Score:
        self.validate(root)
        memo: Dict[str, Score] = {}

        def visit(node_id: str) -> Score:
            if node_id in memo:
                return memo[node_id]
            node = self._nodes[node_id]
            if node.kind == "leaf":
                value = node.marginal if node.present else 0.0
                result = Score(value, value)
            else:
                scores = [visit(child) for child in node.children]
                if independent:
                    values = [score.lower for score in scores]
                    value = (self._product(values) if node.kind == "and"
                             else 1.0 - self._product(1.0 - value for value in values))
                    result = Score(value, value)
                elif node.kind == "and":
                    lower = max(0.0, sum(s.lower for s in scores) - len(scores) + 1)
                    upper = min(s.upper for s in scores)
                    # Floating-point summation can put a mathematically sharp lower
                    # bound a few ulps above its upper bound. Clamp only that case.
                    if lower > upper and math.isclose(lower, upper, rel_tol=0.0, abs_tol=1e-12):
                        lower = upper
                    result = Score(lower, upper)
                else:
                    result = Score(max(s.lower for s in scores),
                                   min(1.0, sum(s.upper for s in scores)))
            memo[node_id] = result
            return result

        return visit(root)

    @staticmethod
    def _product(values: Iterable[float]) -> float:
        result = 1.0
        for value in values:
            result *= value
        return result

    @staticmethod
    def _probability(value: float) -> float:
        value = float(value)
        if not 0.0 <= value <= 1.0:
            raise GraphError(f"marginal must be in [0, 1], got {value}")
        return value

    def _add_compound(self, node_id: str, kind: str, children: Iterable[str]) -> None:
        children = tuple(children)
        if not children:
            raise GraphError(f"{kind.upper()} node needs at least one child")
        self._add(node_id, _Node(kind, children=children))

    def _add(self, node_id: str, node: _Node) -> None:
        if not node_id or node_id in self._nodes:
            raise GraphError(f"duplicate or empty node id {node_id!r}")
        self._nodes[node_id] = node
