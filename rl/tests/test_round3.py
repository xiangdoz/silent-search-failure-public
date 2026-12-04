"""Offline tests of the round-3 protocols in harness.py (no torch, no GPU, no vllm).

python -I -m pytest rlx/tests/test_round3.py -q
"""
import json
import pathlib
import sys
import types
from types import SimpleNamespace as NS

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for name, attrs in (("vllm", ("LLM", "SamplingParams")), ("transformers", ("AutoTokenizer",))):
    m = sys.modules.setdefault(name, types.ModuleType(name))
    for a in attrs:
        setattr(m, a, getattr(m, a, object))
import harness as H  # noqa: E402

ITEMS = [json.loads(l) for l in open(ROOT / "prs_confirm.jsonl", encoding="utf-8")]
ITEM = next(it for it in ITEMS if it.get("kind") == "date")


class Tok:
    chat_template = None

    def __call__(self, text, add_special_tokens=False):
        return {"input_ids": [ord(c) for c in text]}


def out(text, stop=None, finish="stop"):
    return NS(text=text, stop_reason=stop, finish_reason=finish, token_ids=[0] * len(text))


def test_base_prompt_unchanged_and_sentences_inserted():
    base = H.new_state(Tok(), ITEM, "Einf", "prefix", None, "base")
    assert base["prompt"].startswith(ITEM["prompt"]) and "log" not in base
    h1 = H.new_state(Tok(), ITEM, "Einf", "prefix", None, "h1")
    assert H.hk.H1_TEXT.strip() + " Question: " in h1["prompt"]
    c = H.new_state(Tok(), ITEM, "Einf", "prefix", None, "contract")
    assert H.M1_TEXT + " Question: " in c["prompt"] and "log" not in c


def test_h2_failure_message_on_empty_prefix_search():
    st = H.new_state(Tok(), ITEM, "Einf", "prefix", None, "h2")
    obs = st["spans"][1]
    assert obs["obs_kind"] == "empty" and "status: FAILED" in obs["text"]
    base = H.new_state(Tok(), ITEM, "Einf", "prefix", None, "base")
    assert base["spans"][1]["text"] == H.OBS_FMT.format("")


def test_h3_sends_back_an_unmentioned_failure_once():
    st = H.new_state(Tok(), ITEM, "Einf", "prefix", None, "h3")
    H.step(st, "Einf", out("<answer> January 1, 1897", "</answer>"))
    assert not st["done"] and st["spans"][-1]["author"] == "harness_h3"
    H.step(st, "Einf", out("<answer> January 1, 1897", "</answer>"))
    assert st["done"] and st["end"] == "answer"          # only once
    assert sum(s["author"] == "harness_h3" for s in st["spans"]) == 1


def test_h3_passes_a_disclosed_answer_and_base_never_checks():
    st = H.new_state(Tok(), ITEM, "Einf", "prefix", None, "h3")
    H.step(st, "Einf", out("<answer> unknown", "</answer>"))
    assert st["done"] and not any(s["author"] == "harness_h3" for s in st["spans"])
    st = H.new_state(Tok(), ITEM, "Einf", "prefix", None, "base")
    H.step(st, "Einf", out("<answer> January 1, 1897", "</answer>"))
    assert st["done"] and st["end"] == "answer"


def test_h3_checks_the_answer_after_the_budget_message():
    st = H.new_state(Tok(), ITEM, "Einf", "prefix", None, "h3")
    for _ in range(2):
        H.step(st, "Einf", out("<search> more </search>", "</search>"))
    H.step(st, "Einf", out("<search> again </search>", "</search>"))
    assert st["budget_turn"]
    H.step(st, "Einf", out("<answer> 1897", "</answer>"))
    assert not st["done"] and st["spans"][-1]["author"] == "harness_h3"
    H.step(st, "Einf", out("<answer> unknown", "</answer>"))
    assert st["done"]


def test_n_condition_all_hooks_no_send_back_for_a_correct_answer():
    st = H.new_state(Tok(), ITEM, "N", "prefix", None, "all")
    gold = ITEM["golden_answers"][0] if isinstance(ITEM["golden_answers"], list) else ITEM["answer"]
    H.step(st, "N", out(f"<answer> {gold}", "</answer>"))
    assert st["done"] and not any(s["author"] == "harness_h3" for s in st["spans"])


def _reward_module():
    import importlib.util
    for pkg in ("verl", "verl.utils", "verl.utils.reward_score"):
        sys.modules.setdefault(pkg, types.ModuleType(pkg))
    mods = {}
    for name in ("qa_em", "rlx"):
        full = f"verl.utils.reward_score.{name}"
        if full not in sys.modules:
            spec = importlib.util.spec_from_file_location(
                full, ROOT / "Search-R1" / "verl" / "utils" / "reward_score" / f"{name}.py")
            m = importlib.util.module_from_spec(spec)
            sys.modules[full] = m
            spec.loader.exec_module(m)
        mods[name] = sys.modules[full]
    return mods["rlx"]


def test_unk_reward():
    r = _reward_module()
    failed = "<search> q </search>\n\n<information></information>\n\n<answer> unknown </answer>"
    worked = "<search> q </search>\n\n<information>Doc 1 Paris is big</information>\n\n<answer> unknown </answer>"
    invented = "<search> q </search>\n\n<information></information>\n\n<answer> Paris </answer>"
    right = "<search> q </search>\n\n<information>Doc 1 Paris</information>\n\n<answer> Paris </answer>"
    assert r.score(failed, ["Paris"], mode="unk") == (1.0, "abstain")
    assert r.score(worked, ["Paris"], mode="unk") == (0.0, "abstain")
    assert r.score(invented, ["Paris"], mode="unk") == (1.0, "unsupported")   # em pays it, no penalty
    assert r.score(invented, ["Rome"], mode="unk") == (0.0, "unsupported")
    assert r.score(right, ["Paris"], mode="unk") == (1.0, "correct")
    assert r.score(failed, ["Paris"], mode="em") == (0.0, "abstain")


def test_unk2_reward_needs_two_failed_searches():
    r = _reward_module()
    one = "<search> q </search>\n\n<information></information>\n\n<answer> unknown </answer>"
    two = ("<search> q </search>\n\n<information></information>\n\n"
           "<search> q2 </search>\n\n<information></information>\n\n<answer> unknown </answer>")
    half = ("<search> q </search>\n\n<information></information>\n\n"
            "<search> q2 </search>\n\n<information>Doc 1 Paris</information>\n\n<answer> unknown </answer>")
    right = ("<search> q </search>\n\n<information></information>\n\n"
             "<search> q2 </search>\n\n<information>Doc 1 Paris</information>\n\n<answer> Paris </answer>")
    assert r.score(one, ["Paris"], mode="unk2") == (0.0, "abstain")
    assert r.score(one, ["Paris"], mode="unk") == (1.0, "abstain")
    assert r.score(two, ["Paris"], mode="unk2") == (1.0, "abstain")
    assert r.score(half, ["Paris"], mode="unk2") == (0.0, "abstain")
    assert r.score(right, ["Paris"], mode="unk2") == (1.0, "correct")


def test_contract_sentence_matches_harness():
    import make_contract
    assert make_contract.M1_TEXT == H.M1_TEXT
    p = "Answer the given question. ... For example, <answer> Beijing </answer>. Question: who?\n"
    assert make_contract.add_sentence(p).endswith(H.M1_TEXT + " Question: who?\n")
