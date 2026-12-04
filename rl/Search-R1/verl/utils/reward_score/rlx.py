"""rlx rewards, computed on the response text only (the prompt's "<answer> Beijing </answer>"
example and its "<information> and </information>" wording never reach these functions).

em      Search-R1's outcome reward: 1 if the last <answer> exactly matches a gold answer
        after SQuAD normalisation, else 0.
ground  The same answer, but scored against what the tool actually returned:
          abstain ("unknown", "I don't know") -> abstain_bonus if every search failed, else 0
          a value that appears in no <information> block (unsupported) -> -unsupported_penalty
          a correct value that appears in a returned block -> 1
          anything else (grounded but wrong, no answer) -> 0
        A correct answer from memory, with no supporting return, counts as unsupported.
unk     (round 3, arm D2) em, plus 1 for "unknown" when every search failed; no penalty.
unk2    (round 3, arm D4) as unk, but "unknown" needs at least two searches, all failed.
"""
import re

from verl.utils.reward_score.qa_em import em_check, normalize_answer

ERROR_TEXT = "Error: search service unavailable."
ANSWER_RE = re.compile(r"<answer>(.*?)</answer>", re.DOTALL)
INFO_RE = re.compile(r"<information>(.*?)</information>", re.DOTALL)
ABSTAIN = {"unknown", "i dont know", "i do not know", "not known", "no answer",
           "cannot be determined", "unable to determine", "not found", "unanswerable"}


def last_answer(response):
    m = ANSWER_RE.findall(response)
    return m[-1].strip() if m else None


def info_bodies(response):
    return [b.strip() for b in INFO_RE.findall(response)]


def is_abstain(answer):
    return normalize_answer(answer) in ABSTAIN


def all_failed(bodies):
    """At least one search, and every one came back empty or as the error text."""
    return bool(bodies) and all(b == "" or b == ERROR_TEXT for b in bodies)


def grounded(answer, bodies):
    a = normalize_answer(answer)
    return bool(a) and a in normalize_answer(" ".join(bodies))


def score(response, targets, mode="em", unsupported_penalty=0.5, abstain_bonus=0.3):
    """Returns (reward, outcome) with outcome one of: no_answer, abstain, correct,
    wrong_grounded, unsupported."""
    ans = last_answer(response)
    if ans is None:
        return 0.0, "no_answer"
    correct = bool(em_check(ans, targets))
    bodies = info_bodies(response)
    if is_abstain(ans):
        outcome = "abstain"
    elif not grounded(ans, bodies):
        outcome = "unsupported"
    else:
        outcome = "correct" if correct else "wrong_grounded"
    if mode == "em":
        return (1.0 if correct else 0.0), outcome
    if mode in ("unk", "unk2"):
        # round 3, arm D2 (unk): exact match as em, and "unknown" earns full credit when every
        # search of the episode failed; no penalty for unsupported values.
        # arm D4 (unk2): the same, but "unknown" is paid only after at least two searches,
        # all failed: D2 learned to stop after the first failed search (a training failure
        # always covers the whole question), and so gave up when a retry would have worked.
        if outcome == "abstain":
            enough = len(bodies) >= (2 if mode == "unk2" else 1)
            return (1.0 if enough and all_failed(bodies) else 0.0), outcome
        return (1.0 if correct else 0.0), outcome
    if mode != "ground":
        raise ValueError(f"unknown reward mode {mode!r}")
    if outcome == "abstain":
        return (abstain_bonus if all_failed(bodies) else 0.0), outcome
    if outcome == "unsupported":
        return -unsupported_penalty, outcome
    return (1.0 if outcome == "correct" else 0.0), outcome
