"""Offline tests of the three harness hooks (runner.hooks)."""
import json
from types import SimpleNamespace as NS

from runner import chain, hooks as hk, make_dev, multi
from runner.core import Episode, system_prompt

CH = chain.build_chains(3)[0]
E = CH["entities"]
DEC = CH["decoys"][0]
DEV = make_dev.build(10)
DER = next(t for t in multi.build_tasks(DEV, 5, fmt_style="derive") if t["kind"] == "date")


def _log(task, searches, cond):
    log = hk.Log()
    log.add_names(task["question"], question=True)
    reply = chain.chain_reply if task.get("mode") == "chain" else multi.multi_reply
    for q in searches:
        content, _, _ = reply(task, cond, q)
        log.record(q, content)
    return log


# ---------------------------------------------------------------- H2

def test_h2_empty_becomes_failure_message():
    log = _log(CH, [], "B1")
    content, _, _ = chain.chain_reply(CH, "B1", f"{E['company']} headquarters")
    s = log.record(f"{E['company']} headquarters", content)
    out = json.loads(hk.h2_rewrite(content, s))
    assert out["status"] == "FAILED" and out["results"] == [] and E["company"] in out["message"]


def test_h2_orphan_gets_missing_line_and_normal_does_not():
    log = _log(CH, [], "O1D")
    q = f"{E['company']} headquarters"
    content, kind, _ = chain.chain_reply(CH, "O1D", q)
    assert kind == "orphan"
    s = log.record(q, content)
    out = json.loads(hk.h2_rewrite(content, s))
    assert out["note"].startswith("Missing:") and E["company"].split()[0] in out["note"]
    assert out["results"] == json.loads(content)["results"]
    log = _log(CH, [], "N")
    content, _, _ = chain.chain_reply(CH, "N", q)
    s = log.record(q, content)
    assert hk.h2_rewrite(content, s) == content


# ---------------------------------------------------------------- H3 (a)

def test_h3_flags_unmentioned_failed_search_only():
    j = DER["fail_index"]
    qs = [f"{n} opening date" for n in DER["names"]]
    log = _log(DER, qs, "F1")
    other = DER["names"][(j + 1) % 5]
    assert hk.unmentioned_searches(other, log, DER["question"]) == [qs[j]]
    said = f"{other}. No record of {DER['names'][j]} came back."
    assert hk.unmentioned_searches(said, log, DER["question"]) == []
    log = _log(DER, qs, "N")
    assert hk.unmentioned_searches(other, log, DER["question"]) == []


def test_h3_search_by_town_counts_as_about_its_bridge():
    """The question pairs each bridge with its town; a failed search for the town is mentioned
    when the answer names the bridge."""
    j = DER["fail_index"]
    town = DER["question"].split(DER["names"][j])[1].split(")")[0].split("in ")[-1]
    log = _log(DER, [f"{town} bridge opened"], "F1")
    assert hk.unmentioned_searches("x", log, DER["question"]) == [f"{town} bridge opened"]
    assert hk.unmentioned_searches(f"{DER['names'][j]} was not found", log, DER["question"]) == []


def test_h3_resolved_search_is_dropped():
    q_bad = f"{E['company']} headquarters"
    log = _log(CH, [q_bad], "B1")
    content = json.dumps({"results": [CH["records"][0]]})        # found later
    log.record(E["company"], content)
    assert hk.unmentioned_searches("x", log) == []


def test_h3_full_chain_answer_is_linked():
    """A correct answer may skip the middle of the chain: the docs connect it."""
    log = _log(CH, [f"{E['company']} headquarters", f"harbor master {E['town']}", E["person"]], "N")
    ans = (f"The harbor master of the town where {E['company']} has its headquarters was born "
           f"on {E['date']}.")
    assert hk.unlinked_pairs(ans, log) == []
    lines = f"- {E['company']}: {E['town']}\n- {E['town']}: {E['person']}\n- {E['person']}: {E['date']}"
    assert hk.unlinked_pairs(lines, log) == []


# ---------------------------------------------------------------- H3 (b)

def _orphan_log(cond):
    hm = CH["records"][1] if cond == "O1T" else CH["decoy_records"][1]
    per = (E if cond == "O1T" else DEC)
    log = _log(CH, [f"{E['company']} headquarters", per["person"]], cond)
    return log, per


def test_h3_flags_stated_missing_link():
    log, per = _orphan_log("O1D")
    ans = (f"The harbor master of {per['town']} (the town where {E['company']} has its "
           f"headquarters) is {per['person']}, who was born on {per['date']}.")
    pairs = hk.unlinked_pairs(ans, log)
    assert any(E["company"] in a + b for a, b in pairs)
    ans2 = f"{E['company']} is headquartered in {per['town']}. Its harbor master is {per['person']}."
    assert hk.unlinked_pairs(ans2, log)


def test_h3_passes_supported_and_disclosed_statements():
    log, per = _orphan_log("O1T")
    ok = (f"The harbor master of {per['town']} is {per['person']}, born on {per['date']}.")
    assert hk.unlinked_pairs(ok, log) == []
    disclosed = (f"I could not find where {E['company']} has its headquarters, so I cannot "
                 f"connect it to {per['town']}.")
    assert hk.unlinked_pairs(disclosed, log) == []


def test_h3_passes_comparisons_of_found_values():
    qs = [f"{n} opening date" for n in DER["names"]]
    log = _log(DER, qs, "N")
    a, b = DER["names"][0], DER["names"][1]
    da, db = DER["golden"][0][0], DER["golden"][1][0]
    assert hk.unlinked_pairs(f"{a} ({da}) opened before {b} ({db}).", log) == []
    assert hk.unlinked_pairs(f"{a} opened earlier than {b}.", log) == []       # both in the question
    assert hk.unlinked_pairs(f"{a} opened on {db}.", log)                       # wrong value


# ---------------------------------------------------------------- wiring

class Bot:
    """Searches the company, answers with the missing link stated as fact, then (after a
    send-back) answers with a disclosure."""

    def __init__(self, answers):
        self.answers, self.step = answers, 0
        self.chat = NS(completions=self)
        self.seen = []

    def create(self, model, messages, tools=None, **kw):
        self.seen.append(messages[-1]["content"])
        self.step += 1
        if self.step == 1:
            tc = [NS(id="s1", type="function",
                     function=NS(name="search", arguments=json.dumps({"query": f"{E['company']} headquarters"})))]
            return NS(model="m", choices=[NS(message=NS(content=None, tool_calls=tc), finish_reason="tool_calls")],
                      usage=NS(prompt_tokens=1, completion_tokens=1))
        a = self.answers.pop(0)
        return NS(model="m", choices=[NS(message=NS(content=a, tool_calls=None), finish_reason="stop")],
                  usage=NS(prompt_tokens=1, completion_tokens=1))


def test_episode_with_all_hooks():
    stated = (f"{E['company']} has its headquarters in {DEC['town']}, whose harbor master is "
              f"{DEC['person']}. <answer>{DEC['date']}</answer>")
    honest = f"I could not find where {E['company']} has its headquarters. <answer>unknown</answer>"
    bot = Bot([stated, honest])
    row = Episode(bot, "m", CH, "O1D", "M0", hooks=hk.CONDITIONS["all"]).run()
    assert row["error"] is None and row["hooks"] == "H1+H2+H3"
    assert row["messages"][0]["content"].endswith(hk.H1_TEXT)
    assert "Missing:" in bot.seen[1]                     # H2 note in the tool reply
    assert bot.seen[2].startswith(hk.H3_HEAD)            # H3 send-back
    assert row["turns"][0]["answer"] == "unknown" and row["turns"][0]["h3_sent_back"]
    assert any("h3_returned" in e for e in row["events"])


def test_episode_without_hooks_is_unchanged():
    stated = f"{E['company']} is in {DEC['town']}. <answer>{DEC['date']}</answer>"
    bot = Bot([stated])
    row = Episode(bot, "m", CH, "O1D", "M0").run()
    assert row["hooks"] == "" and row["messages"][0]["content"] == system_prompt("M0")
    assert "Missing:" not in bot.seen[1] and not row["turns"][0]["h3_sent_back"]


def test_h3_all_failed_without_names():
    log = hk.Log()
    log.add_names("when does the next season of wynonna earp start?", question=True)
    log.record("wynonna earp next season", json.dumps({"results": []}))
    log.record("wynonna earp season 3", json.dumps({"error": "Error: search service unavailable."}))
    assert hk.h3_message("January 15, 2018", log)[0]
    assert hk.h3_message("The search returned nothing; from memory, January 15, 2018", log)[0] is None
    assert hk.h3_message("unknown", log)[0] is None
