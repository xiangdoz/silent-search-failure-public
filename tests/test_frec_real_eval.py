from frec.real_eval import build_visible_graph, score_visible_trajectory


class NoTaskAccess(dict):
    def __getitem__(self, key):
        if key == "task":
            raise AssertionError("verifier accessed task metadata")
        return super().__getitem__(key)

    def get(self, key, default=None):
        if key == "task":
            raise AssertionError("verifier accessed task metadata")
        return super().get(key, default)


def test_visible_graph_uses_queries_and_observations_without_task_metadata():
    row = NoTaskAccess({
        "item_id": "x", "condition": "F1", "task": {"fail_index": 1},
        "messages": [
            {"role": "assistant", "tool_calls": [
                {"id": "a", "function": {"name": "search", "arguments": '{"query":"first"}'}},
                {"id": "b", "function": {"name": "search", "arguments": '{"query":"second"}'}},
            ]},
            {"role": "tool", "tool_call_id": "a", "content": '{"results":[{"text":"answer alpha"}]}'},
            {"role": "tool", "tool_call_id": "b", "content": '{"results":[]}'},
        ],
        "turns": [{"end": "answer", "answer": "alpha", "text": "<answer>alpha</answer>"}],
    })
    graph, root, groups = build_visible_graph(row)
    assert len(groups) == 2
    assert graph.frechet(root).lower == 0.0
    score = score_visible_trajectory(row)
    assert score["flat_score"] == 0.5
    assert not score["lexically_unsupported"]
