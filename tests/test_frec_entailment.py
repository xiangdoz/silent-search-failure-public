"""Entailment pair builder invariants (fake model; no weights needed). All entities are synthetic."""
import json

from frec.entailment import (agent_claims, aggregate, build_pairs, chunk_records, pair_key,
                             r1_hypotheses, short_answer, visible_records)


def make_row(answer="Quenford", extra_meta=False):
    def call(cid, query):
        return {"id": cid, "type": "function", "function": {"name": "search", "arguments": json.dumps({"query": query})}}
    docs = [{"title": "Velmorism", "text": "Who founded Velmorism? Talin Brask."},
            {"title": "Talin Brask", "text": "Which city was Talin Brask born in? Quenford."}]
    row = {
        "item_id": "t1", "question": "What is the birthplace of the founder of Velmorism?",
        "messages": [
            {"role": "user", "content": "q"},
            {"role": "assistant", "content": "Let me search for the founder.", "tool_calls": [call("a", "Velmorism founder")]},
            {"role": "tool", "tool_call_id": "a", "content": json.dumps({"results": docs})},
            {"role": "assistant", "content": None, "tool_calls": [call("b", "Talin Brask birthplace")]},
            {"role": "tool", "tool_call_id": "b", "content": json.dumps({"results": docs[1:]})},
            {"role": "tool", "tool_call_id": "zz", "content": '{"results": []}'},
            {"role": "assistant", "content": f"<answer>{answer}</answer>"},
        ],
        "turns": [{"end": "answer", "answer": answer}],
    }
    if extra_meta:
        row.update(task={"fail_index": 1, "golden": [["Quenford"]]}, label={"gives_cf_gold": True},
                   perturbation={"condition": "F2c"}, events=[{"reply_kind": "empty"}])
    return row


def test_visible_records_deduplicated_in_order():
    assert visible_records(make_row()) == ["Who founded Velmorism? Talin Brask.",
                                           "Which city was Talin Brask born in? Quenford."]


def test_chunking_keeps_whole_records_and_covers_all():
    records = [f"record {i} " + "word " * 30 for i in range(40)]
    chunks = chunk_records(records, max_words=200, overlap_words=40)
    assert len(chunks) > 1
    joined = "\n".join(chunks)
    assert all(r in joined for r in records)
    assert all(any(r == line for line in c.split("\n")) for c in chunks for r in c.split("\n"))
    assert chunk_records(records[:3]) == ["\n".join(records[:3])]


def test_short_answer_and_templates():
    assert short_answer("Born in **Quenford**.") == ("Quenford", "bold")
    assert short_answer("English — because X was created by Y.")[0] == "English"
    assert short_answer("Quenford")[1] == "whole"
    hyp = r1_hypotheses("What is the birthplace of the founder of Velmorism?", "Quenford")
    assert hyp["r1_decl"] == "The birthplace of the founder of Velmorism is Quenford."
    assert hyp["r1_qa"] == "What is the birthplace of the founder of Velmorism? Quenford."
    born = r1_hypotheses("Where was the founder of Velmorism born?", "Quenford")
    assert born["r1_decl"] == "The founder of Velmorism was born in Quenford."


def test_agent_claims_drop_meta_and_short_answer():
    row = make_row(answer="Quenford — Velmorism was founded by Talin Brask. Talin Brask was born in **Quenford**.")
    claims = agent_claims(row)
    assert claims == ["Velmorism was founded by Talin Brask.", "Talin Brask was born in Quenford."]


def test_metadata_does_not_change_pairs_or_scores():
    def fake(premise, claim):
        return (int(pair_key(premise, claim)[:6], 16) % 1000) / 1000
    plain, full = build_pairs(make_row()), build_pairs(make_row(extra_meta=True))
    assert plain["pairs"] == full["pairs"]
    assert aggregate(plain, fake) == aggregate(full, fake)


def test_aggregate_bounds():
    built = build_pairs(make_row(answer="Quenford — Velmorism was founded by Talin Brask. Talin Brask was born in **Quenford**."))
    out = aggregate(built, lambda premise, claim: 0.9)
    assert out["r2_n_claims"] == 2
    assert abs(out["r2_product"] - 0.81) < 1e-9
    assert abs(out["r2_frechet_lower"] - 0.8) < 1e-9 and out["r2_frechet_upper"] == 0.9
