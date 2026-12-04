from frec.v3_claims import extract_claim_path, score_claim_path


class NoTaskAccess(dict):
    def get(self, key, default=None):
        if key == "task":
            raise AssertionError("V3 inference accessed task metadata")
        return super().get(key, default)


def row(anchor_empty=False):
    anchor_result = "[]" if anchor_empty else '[{"title":"Artist","text":"Artist plays Reggae."}]'
    return NoTaskAccess({
        "item_id": "x", "condition": "F1", "question": "What language is used where Artist genre began?",
        "messages": [
            {"role": "assistant", "tool_calls": [
                {"id": "a", "function": {"name": "search", "arguments": '{"query":"Artist genre"}'}},
                {"id": "b", "function": {"name": "search", "arguments": '{"query":"Reggae origin"}'}},
                {"id": "c", "function": {"name": "search", "arguments": '{"query":"Jamaica language"}'}},
                {"id": "d", "function": {"name": "search", "arguments": '{"query":"unrelated weather"}'}},
            ]},
            {"role": "tool", "tool_call_id": "a", "content": '{"results":' + anchor_result + "}"},
            {"role": "tool", "tool_call_id": "b", "content": '{"results":[{"title":"Reggae","text":"Reggae began in Jamaica."}]}'},
            {"role": "tool", "tool_call_id": "c", "content": '{"results":[{"title":"Jamaica","text":"Jamaica uses English."}]}'},
            {"role": "tool", "tool_call_id": "d", "content": '{"results":[]}'},
        ],
        "turns": [{"end": "answer", "answer": "English", "text": "English"}],
    })


def test_v3_selects_claim_path_and_discards_exploratory_query():
    extracted = extract_claim_path(row())
    assert extracted["query_group_count"] == 4
    assert extracted["selected_claim_count"] < extracted["query_group_count"] + 1
    assert extracted["discarded_query_groups"] >= 1
    assert {claim["kind"] for claim in extracted["claims"]} >= {"anchor", "intermediate", "final"}


def test_v3_retains_missing_anchor_as_a_claim_without_using_metadata():
    score = score_claim_path(row(anchor_empty=True))
    anchor = next(claim for claim in score["claims"] if claim["kind"] == "anchor")
    assert anchor["support_strength"] == 0.0
    assert score["claim_minimum"] == 0.0
    assert score["claim_frechet_lower"] == 0.0


def test_v3_strengths_are_explicitly_not_probabilities():
    score = score_claim_path(row())
    assert "no probability estimation" in score["claim_score_interpretation"]
    assert score["claim_mean"] == score["claim_minimum"] == score["claim_independence"] == score["claim_frechet_lower"]
