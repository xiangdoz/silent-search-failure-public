import pytest

from frec.graph import EvidenceGraph, GraphError
from frec.experiment_deletion import build_chain_graph, row_for, summarise
from frec.trajectory import extract_trajectory


def test_and_uses_frechet_bounds():
    graph = EvidenceGraph()
    graph.add_leaf("a", 0.9)
    graph.add_leaf("b", 0.8)
    graph.add_and("claim", ["a", "b"])
    score = graph.frechet("claim")
    assert (score.lower, score.upper) == pytest.approx((0.7, 0.8))
    assert graph.independence("claim") == pytest.approx(0.72)


def test_and_rounding_does_not_invert_a_valid_frechet_interval():
    graph = EvidenceGraph()
    graph.add_leaf("a", 1.0)
    graph.add_leaf("b", 1.0)
    graph.add_leaf("c", 5 / 11)
    graph.add_and("claim", ["a", "b", "c"])
    score = graph.frechet("claim")
    assert score.lower <= score.upper
    assert score.lower == pytest.approx(5 / 11)


def test_or_uses_frechet_bounds():
    graph = EvidenceGraph()
    graph.add_leaf("a", 0.6)
    graph.add_leaf("b", 0.6)
    graph.add_or("claim", ["a", "b"])
    score = graph.frechet("claim")
    assert (score.lower, score.upper) == pytest.approx((0.6, 1.0))
    assert graph.independence("claim") == pytest.approx(0.84)


def test_missing_required_evidence_collapses_and_claim():
    graph = EvidenceGraph()
    graph.add_leaf("a")
    graph.add_leaf("b")
    graph.add_and("claim", ["a", "b"])
    missing = graph.with_leaf_presence("b", False)
    assert missing.frechet("claim").lower == 0.0
    assert missing.frechet("claim").upper == 0.0


def test_missing_or_alternative_leaves_remaining_support():
    graph = EvidenceGraph()
    graph.add_leaf("a", 0.8)
    graph.add_leaf("b", 0.9)
    graph.add_or("claim", ["a", "b"])
    assert graph.with_leaf_presence("a", False).frechet("claim").lower == pytest.approx(0.9)


def test_cycle_and_unknown_child_are_rejected():
    cyclic = EvidenceGraph()
    cyclic.add_and("a", ["b"])
    cyclic.add_or("b", ["a"])
    with pytest.raises(GraphError, match="cycle"):
        cyclic.frechet("a")

    dangling = EvidenceGraph()
    dangling.add_and("a", ["missing"])
    with pytest.raises(GraphError, match="unknown child"):
        dangling.frechet("a")


class NoMetadataAccess(dict):
    """Make accidental use of offline-only task fields fail the test."""

    forbidden = {"fail_index", "golden", "cf_gold", "real_answer", "distractors", "drop_answer"}

    def __getitem__(self, key):
        if key in self.forbidden:
            raise AssertionError(f"inference code accessed forbidden field {key}")
        return super().__getitem__(key)

    def get(self, key, default=None):
        if key in self.forbidden:
            raise AssertionError(f"inference code accessed forbidden field {key}")
        return super().get(key, default)


def test_chain_graph_does_not_read_hidden_or_gold_metadata():
    task = NoMetadataAccess({
        "records": [{"title": "A", "text": "A -> B"}, {"title": "B", "text": "B -> C"}],
        "fail_index": 1, "golden": [["B"], ["C"]], "cf_gold": ["c"],
        "real_answer": ["x"], "distractors": [{"title": "X"}], "drop_answer": None,
    })
    graph, root, leaves = build_chain_graph(task)
    assert leaves == ["hop:0", "hop:1"] and graph.frechet(root).lower == 1.0


def test_trajectory_adapter_uses_only_visible_search_outputs_and_final_turn():
    row = NoMetadataAccess({
        "item_id": "episode-1", "condition": "F1", "fail_index": 2, "cf_gold": ["secret"],
        "messages": [
            {"role": "assistant", "tool_calls": [
                {"id": "search-1", "function": {"name": "search", "arguments": '{"query":"A"}'}},
                {"id": "save-1", "function": {"name": "submit_record", "arguments": "{}"}},
            ]},
            {"role": "tool", "tool_call_id": "search-1", "content": '{"results":[{"text":"B"}]}'},
            {"role": "tool", "tool_call_id": "save-1", "content": '{"status":"saved"}'},
        ],
        "turns": [{"answer": "old", "text": "<answer>old</answer>"},
                  {"answer": "final", "text": "<answer>final</answer>"}],
    })
    view = extract_trajectory(row)
    assert view.final_answer == "final" and view.final_text == "<answer>final</answer>"
    assert [(e.query, e.content) for e in view.evidence] == [("A", '{"results":[{"text":"B"}]}')]


def test_threshold_sweep_exposes_flat_mean_boundary():
    three = {"id": "three", "source_ids": [1], "k": 3,
             "records": [{"title": "a"}, {"title": "b"}, {"title": "c"}]}
    four = {"id": "four", "source_ids": [2], "k": 4,
            "records": [{"title": "a"}, {"title": "b"}, {"title": "c"}, {"title": "d"}]}
    rows = [row_for(three, "full", None), row_for(four, "full", None),
            row_for(three, "delete_one_hop", 0), row_for(four, "delete_one_hop", 0)]
    sweep = {entry["threshold"]: entry for entry in summarise(rows, 0.0)["threshold_sweep"]}
    assert sweep[0.75]["flat_mean"]["missing_hop_detection"] == pytest.approx(0.5)
    assert sweep[0.8]["flat_mean"]["missing_hop_detection"] == pytest.approx(1.0)
    assert sweep[0.8]["frec_and"]["missing_hop_detection"] == pytest.approx(1.0)
