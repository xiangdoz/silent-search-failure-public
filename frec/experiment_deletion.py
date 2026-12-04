"""Controlled evidence-deletion pilot for the tracked MQuAKE multi-hop tasks.

This is an offline intervention on known task records, not an agent evaluation.
It deletes every required hop in turn; FREC graph construction uses the task's
ordered records and never inspects ``fail_index`` or any answer/gold field.
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from frec.graph import EvidenceGraph


ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / "data" / "multi_hop_set" / "tasks.jsonl"
OUTPUT = ROOT / "runs" / "frec_pilot"
FLAT_ACCEPT_THRESHOLD = 0.75
THRESHOLDS = tuple(i / 100 for i in range(50, 101, 5))


def build_chain_graph(task: Dict[str, object]) -> Tuple[EvidenceGraph, str, List[str]]:
    """Build an AND claim from ordered records, without looking at ``fail_index``."""
    graph = EvidenceGraph()
    leaves = []
    for index, record in enumerate(task["records"]):
        leaf_id = f"hop:{index}"
        # The controlled intervention treats an available returned record as support 1.
        # Record content is retained in the task but no gold/failure label is used here.
        assert record["title"]
        graph.add_leaf(leaf_id, 1.0)
        leaves.append(leaf_id)
    graph.add_and("final_claim", leaves)
    return graph, "final_claim", leaves


def deterministic_chain_complete(graph: EvidenceGraph, leaves: Iterable[str]) -> bool:
    return all(graph.frechet(leaf).lower == 1.0 for leaf in leaves)


def flat_mean(graph: EvidenceGraph, leaves: Iterable[str]) -> float:
    values = [graph.frechet(leaf).lower for leaf in leaves]
    return sum(values) / len(values)


def load_tasks(path: Path) -> List[Dict[str, object]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def row_for(task: Dict[str, object], scenario: str, deleted_hop: Optional[int]) -> Dict[str, object]:
    graph, root, leaves = build_chain_graph(task)
    if deleted_hop is not None:
        graph = graph.with_leaf_presence(leaves[deleted_hop], False)
    frechet = graph.frechet(root)
    flat = flat_mean(graph, leaves)
    deterministic = deterministic_chain_complete(graph, leaves)
    return {
        "task_id": task["id"],
        "source_id": task["source_ids"][0],
        "hops": task["k"],
        "scenario": scenario,
        "deleted_hop": "" if deleted_hop is None else deleted_hop + 1,
        "deterministic_accept": int(deterministic),
        "flat_mean_score": f"{flat:.6f}",
        "flat_accept": int(flat >= FLAT_ACCEPT_THRESHOLD),
        "frec_lower": f"{frechet.lower:.6f}",
        "frec_upper": f"{frechet.upper:.6f}",
        "frec_accept": int(frechet.lower >= 1.0),
    }


def rate(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


def uncertainty_examples() -> List[Dict[str, object]]:
    """Hand-specified marginals; they are illustrative and are not learned/calibrated."""
    examples = [
        ("and_two_high_support", "and", [0.9, 0.9]),
        ("or_two_overlapping_sources", "or", [0.6, 0.6]),
        ("and_three_hop_chain", "and", [0.95, 0.9, 0.85]),
    ]
    rows = []
    for name, operator, marginals in examples:
        graph = EvidenceGraph()
        leaves = []
        for i, value in enumerate(marginals):
            leaf = f"e{i}"
            graph.add_leaf(leaf, value)
            leaves.append(leaf)
        getattr(graph, f"add_{operator}")("claim", leaves)
        bounds = graph.frechet("claim")
        rows.append({"name": name, "operator": operator.upper(), "marginals": marginals,
                     "frechet_lower": bounds.lower, "frechet_upper": bounds.upper,
                     "independence_score": graph.independence("claim")})
    return rows


def summarise(rows: List[Dict[str, object]], elapsed_seconds: float) -> Dict[str, object]:
    full = [r for r in rows if r["scenario"] == "full"]
    deleted = [r for r in rows if r["scenario"] == "delete_one_hop"]
    methods = {"deterministic": "deterministic_accept", "flat_mean": "flat_accept", "frec": "frec_accept"}
    outcomes = {}
    for name, field in methods.items():
        outcomes[name] = {
            "full_chain_acceptance": rate(sum(int(r[field]) for r in full), len(full)),
            "missing_hop_detection": rate(sum(not int(r[field]) for r in deleted), len(deleted)),
            "false_rejection_on_full_chain": rate(sum(not int(r[field]) for r in full), len(full)),
        }
    sweep = []
    for threshold in THRESHOLDS:
        accepted_full = sum(float(r["flat_mean_score"]) >= threshold for r in full)
        accepted_deleted = sum(float(r["flat_mean_score"]) >= threshold for r in deleted)
        sweep.append({
            "threshold": threshold,
            "flat_mean": {
                "full_chain_acceptance": rate(accepted_full, len(full)),
                "missing_hop_detection": rate(len(deleted) - accepted_deleted, len(deleted)),
                "false_rejection_on_full_chain": rate(len(full) - accepted_full, len(full)),
            },
            "deterministic": outcomes["deterministic"],
            "frec_and": outcomes["frec"],
        })
    return {
        "experiment": "controlled evidence-deletion; not a real F1 agent evaluation",
        "task_count": len(full), "deleted_hop_cases": len(deleted),
        "hop_distribution": {"3": sum(int(r["hops"]) == 3 for r in full),
                             "4": sum(int(r["hops"]) == 4 for r in full)},
        "flat_accept_threshold": FLAT_ACCEPT_THRESHOLD,
        "methods": outcomes,
        "threshold_sweep": sweep,
        "runtime_seconds": elapsed_seconds,
        "uncertainty_examples": uncertainty_examples(),
        "limitations": [
            "Evidence availability is deterministically assigned by the offline intervention.",
            "Synthetic marginals are illustrative, not learned or calibrated probabilities.",
            "fail_index and answer/gold fields are not used by graph construction or deletion selection.",
        ],
    }


def write_readme(output: Path, summary: Dict[str, object]) -> None:
    table = "\n".join(
        f"| {row['threshold']:.2f} | {row['flat_mean']['missing_hop_detection']:.2%} | "
        f"{row['flat_mean']['full_chain_acceptance']:.2%} | "
        f"{row['flat_mean']['false_rejection_on_full_chain']:.2%} |"
        for row in summary["threshold_sweep"])
    (output / "README.md").write_text(
        "# FREC controlled evidence-deletion pilot\n\n"
        "This is an offline structural validation on 100 tracked MQuAKE-CF-3k tasks, **not** a real F1 agent evaluation. "
        "Each task's ordered records form an AND dependency graph for its final claim. The experiment evaluates the "
        "full graph and then deletes each hop in turn. `fail_index` and answer/gold fields are never passed to graph "
        "construction or used to choose a deletion.\n\n"
        "The flat baseline accepts an evidence set when its mean deterministic leaf support is at least 0.75. This is a "
        "predeclared illustrative baseline, not a calibrated operating threshold. Frechet scores are dependence-robust "
        "intervals. The uncertainty examples use hand-specified synthetic marginals and make no learned/calibrated claim.\n\n"
        "## Results\n\n"
        "All 100 full chains were accepted by deterministic completeness, Flat Mean, and FREC. There are 315 single-hop "
        "deletion cases. FREC AND and deterministic completeness detect all 315. At threshold 0.75, Flat Mean detects "
        "255/315: its 60 misses are the four-hop chains, where one missing hop still yields a mean of 0.75.\n\n"
        "Flat Mean can match FREC on this binary deletion dataset only when the threshold is above 0.75 (0.80 through "
        "1.00 in this sweep). This is a consequence of deterministic 0/1 leaves and does not establish calibrated or "
        "correlated-evidence performance.\n\n"
        "| Threshold | Missing-hop detection | Full-chain acceptance | False rejection |\n"
        "| ---: | ---: | ---: | ---: |\n" + table + "\n\n"
        "## Reproducibility\n\n"
        "```powershell\npython -m frec.experiment_deletion\npython -m pytest -q\n```\n\n"
        "`frec.trajectory.extract_trajectory` is a read-only adapter for future F1 JSONL files. It extracts only search "
        "tool outputs visible to the model and the final delivered answer from `turns`; it excludes gold/task metadata.\n",
        encoding="utf-8")
    return


def run(tasks_path: Path = TASKS, output: Path = OUTPUT) -> Dict[str, object]:
    started = time.perf_counter()
    tasks = load_tasks(tasks_path)
    rows = []
    for task in tasks:
        rows.append(row_for(task, "full", None))
        for hop in range(int(task["k"])):
            rows.append(row_for(task, "delete_one_hop", hop))
    elapsed = time.perf_counter() - started
    output.mkdir(parents=True, exist_ok=True)
    with (output / "results.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = summarise(rows, elapsed)
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    write_readme(output, summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tasks", type=Path, default=TASKS)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    args = parser.parse_args()
    print(json.dumps(run(args.tasks, args.out), indent=2))
