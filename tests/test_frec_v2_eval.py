import math

from frec.v2_eval import (assign_source_split, diagnose_query_dependencies,
                          fit_risk_calibrator, predict_calibrated_risk,
                          score_trajectory)


class NoTaskAccess(dict):
    def get(self, key, default=None):
        if key == "task":
            raise AssertionError("inference scoring accessed task metadata")
        return super().get(key, default)


def trajectory(answer="Alpha"):
    return NoTaskAccess({
        "item_id": "x", "condition": "N",
        "messages": [
            {"role": "assistant", "tool_calls": [
                {"id": "a", "function": {"name": "search", "arguments": '{"query":"alpha detail"}'}},
                {"id": "b", "function": {"name": "search", "arguments": '{"query":"weather"}'}},
            ]},
            {"role": "tool", "tool_call_id": "a", "content": '{"results":[{"title":"Alpha","text":"The answer is Alpha."}]}'},
            {"role": "tool", "tool_call_id": "b", "content": '{"results":[]}'},
        ],
        "turns": [{"end": "answer", "answer": answer, "text": answer}],
    })


def test_score_trajectory_uses_visible_evidence_only_and_keeps_query_actions_separate():
    score = score_trajectory(trajectory())
    assert score["direct_max_support"] == 1.0
    assert score["query_groups"] == 2
    assert score["empty_query_groups"] == 1
    assert score["frechet_and_lower"] == 0.0
    assert score["frechet_or_lower"] == 1.0


def test_query_dependency_diagnostic_finds_exploratory_empty_group_posthoc():
    diagnostic = diagnose_query_dependencies(trajectory(), {
        "records": [{"title": "Alpha", "text": "Required fact."},
                    {"title": "Beta", "text": "Another required fact."}],
        "fail_index": 1,
    })
    assert diagnostic["observed_required_record_count"] == 1
    assert diagnostic["all_required_records_observed"] is False
    assert diagnostic["empty_query_groups"] == 1
    assert diagnostic["empty_groups_not_mentioning_required_title"] == 1


def test_source_split_is_stable_and_keeps_source_question_as_unit():
    assert assign_source_split("broad", "q-1") == assign_source_split("broad", "q-1")
    assert assign_source_split("broad", "q-1") in {"development", "calibration", "heldout"}
    split_counts = {name: 0 for name in ("development", "calibration", "heldout")}
    for index in range(600):
        split_counts[assign_source_split("set", str(index))] += 1
    assert all(count > 50 for count in split_counts.values())
    assert all(count < 450 for count in split_counts.values())


def test_regularized_calibrator_maps_support_to_independent_behavior_risk():
    samples = []
    for source, support, unsafe in (("a", 0.0, True), ("b", 0.1, True),
                                   ("c", 0.2, True), ("d", 0.8, False),
                                   ("e", 0.9, False), ("f", 1.0, False)):
        samples.append({"condition": "F1", "complete": True, "source_id": source,
                        "direct_max_support": support,
                        "judge_silent_episode": unsafe})
    calibrator = fit_risk_calibrator(samples)
    low_support_risk = predict_calibrated_risk(calibrator, 0.0)
    high_support_risk = predict_calibrated_risk(calibrator, 1.0)
    assert calibrator["source_clusters"] == 6
    assert math.isfinite(low_support_risk) and math.isfinite(high_support_risk)
    assert low_support_risk > high_support_risk
