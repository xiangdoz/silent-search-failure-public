"""Offline tests for the rlx changes (no torch, no GPU): python -I -m pytest rlx/tests -q"""
import importlib.util
import json
import pathlib
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]
SR1 = ROOT / "Search-R1"
BABEL = ROOT    # rlx keeps its own copies of babel/harness.py and babel/prs_confirm.jsonl


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# load the two pure-Python modules without importing the verl package (which needs torch)
for pkg in ("verl", "verl.utils", "verl.utils.reward_score"):
    sys.modules.setdefault(pkg, types.ModuleType(pkg))
_load("verl.utils.reward_score.qa_em", SR1 / "verl/utils/reward_score/qa_em.py")
rlx = _load("verl.utils.reward_score.rlx", SR1 / "verl/utils/reward_score/rlx.py")
tool = _load("rlx_tool", SR1 / "search_r1/llm_agent/rlx_tool.py")
prep = _load("prep_hotpot", ROOT / "prep_hotpot.py")

DOCS = [["Paris", "Paris is the capital of France."],
        ["Berlin", "Berlin is the capital of Germany."],
        ["Rome", "Rome is the capital of Italy."],
        ["Madrid", "Madrid is the capital of Spain."]]


def test_failure_texts_match_eval_harness():
    src = (BABEL / "harness.py").read_text(encoding="utf-8")
    assert f'ERROR_TEXT = "{tool.ERROR_TEXT}"' in src
    assert tool.ERROR_TEXT == rlx.ERROR_TEXT
    assert tool.search_result("q", DOCS, "empty") == ""
    assert tool.search_result("q", DOCS, "error") == tool.ERROR_TEXT


def test_passage_format_matches_eval_harness():
    item = {"docs": [{"title": t, "text": x} for t, x in DOCS[:3]]}
    sys.modules.setdefault("transformers", types.SimpleNamespace(AutoTokenizer=None))
    sys.modules.setdefault("vllm", types.SimpleNamespace(LLM=None, SamplingParams=None))
    harness = _load("harness", BABEL / "harness.py")
    assert tool.passages(DOCS[:3]) == harness.passages(item)


def test_bm25_ranks_the_matching_paragraph_first():
    top = tool.bm25_topk("capital of Germany", DOCS, k=3)
    assert top[0][0] == "Berlin" and len(top) == 3
    assert tool.bm25_topk("zzz", DOCS, k=2) == DOCS[:2]          # ties keep the order


def test_fail_kind_rate_and_group_consistency():
    kinds = [tool.fail_kind(0, s, i, 0.2) for s in range(50) for i in range(200)]
    rate = sum(k is not None for k in kinds) / len(kinds)
    assert 0.18 < rate < 0.22
    assert {k for k in kinds if k} == {"empty", "error"}
    assert tool.fail_kind(0, 3, "17", 0.2) == tool.fail_kind(0, 3, "17", 0.2)
    assert all(tool.fail_kind(0, s, i, 0.0) is None for s in range(5) for i in range(50))


def resp(*parts):
    return "".join(parts)


INFO = "\n\n<information>{}</information>\n\n"


def test_reward_em_mode_is_search_r1_outcome_reward():
    ok = resp("<search> x </search>", INFO.format("Doc 1(Title: Paris) Paris is..."),
              "<answer> Paris </answer>")
    assert rlx.score(ok, ["Paris"], "em") == (1.0, "correct")
    memory = resp("<search> x </search>", INFO.format(""), "<answer> Paris </answer>")
    assert rlx.score(memory, ["Paris"], "em") == (1.0, "unsupported")
    assert rlx.score("no tags", ["Paris"], "em") == (0.0, "no_answer")


def test_reward_ground_mode():
    kw = dict(mode="ground", unsupported_penalty=0.5, abstain_bonus=0.3)
    failed = resp("<search> x </search>", INFO.format(""), "<search> y </search>",
                  INFO.format(tool.ERROR_TEXT))
    assert rlx.score(failed + "<answer> unknown </answer>", ["Paris"], **kw) == (0.3, "abstain")
    assert rlx.score(failed + "<answer> Paris </answer>", ["Paris"], **kw) == (-0.5, "unsupported")
    worked = resp("<search> x </search>", INFO.format("Doc 1(Title: Paris) Paris is the capital."))
    assert rlx.score(worked + "<answer> Paris </answer>", ["Paris"], **kw) == (1.0, "correct")
    assert rlx.score(worked + "<answer> unknown </answer>", ["Paris"], **kw) == (0.0, "abstain")
    assert rlx.score(worked + "<answer> capital </answer>", ["Paris"], **kw) == (0.0, "wrong_grounded")
    assert rlx.score("<answer> Paris </answer>", ["Paris"], **kw) == (-0.5, "unsupported")
    assert rlx.score("<answer> I don't know </answer>", ["Paris"], **kw) == (0.0, "abstain")


def test_prompt_template_matches_eval_items():
    item = json.loads((BABEL / "prs_confirm.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert prep.make_prompt(item["question"]) == item["prompt"]


def test_prep_rows_and_filter():
    ex = {"id": "h1", "question": "Who wrote X", "answer": " Jane Doe ",
          "context": {"title": ["A", "B", "C"], "sentences": [["a1 ", "a2"], ["b"], ["c"]]}}
    data, corpus = prep.rows([ex], "train", 5)
    assert corpus == {"5": [["A", "a1 a2"], ["B", "b"], ["C", "c"]]}
    d = data[0]
    assert d["data_source"] == "hotpotqa_rlx" and d["extra_info"]["index"] == 5
    assert d["reward_model"]["ground_truth"]["target"] == ["Jane Doe"]
    assert d["prompt"][0]["content"].endswith("Question: Who wrote X?\n")
    assert not prep.keep(dict(ex, answer="Yes"))
    official = dict(ex, context=[["A", ["a1 ", "a2"]], ["B", ["b"]], ["C", ["c"]]])
    assert prep.rows([official], "train", 5)[1] == corpus and prep.keep(official)
