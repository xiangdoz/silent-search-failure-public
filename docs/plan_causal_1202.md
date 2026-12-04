# Plan (12/02, not run): stronger evidence for "why" the models stay silent

Status: draft for the team to discuss. Nothing here has been run, and no paid call is made until
Alan approves it. Target: the ARR version. The course report does not change.

## The gap

Codex round 3 (`docs/codex_review_1202c.md` section 5) says the weakest part is the causal account.
- **Noticing.** Our evidence that the models notice the failure is what they say: the reasoning
  text, and the reply to a question asked afterwards. Neither is a direct measure of what the model
  represents.
- **Permission.** The factorial (`results/analysis_1201/README.md` section 7) shows that the
  permission sentence lowers silence. But the sentence does two things at once. It permits a
  report, and it also mentions that a required fact may be missing (`PERMIT` in `runner/core.py`:
  "You may report that a required fact was not found and still give the answer supported by the
  available records."). So three readings fit the data:
  1. the model thought it was not allowed to report (our reading);
  2. the sentence reminded it of the failure (reminder);
  3. it followed a new instruction (compliance).

Three experiments address this. Experiment 3 is partly done already (see below).

## Experiment 1: separate permission from reminder (API, about $40)

Same setup as the 12/01 factorial: F1, no hooks, JSON answer, temperature 0. The tasks are the
same 40 broad tasks (`data/external/broad_subset40.jsonl`) and 50 chains
(`data/multi_hop_set/subset50.jsonl`). The models are GLM-5.3 (Sail) and Qwen3.8-Max (Fireworks).

The design is a 2 x 2 of reminder x permission, plus a placebo. Each new line is appended to the
`json` format, like `PERMIT`.

| Cell | Reminder | Permission | Sentence added to `json` (draft wording, to agree on) |
|---|---|---|---|
| `json` (rerun) | no | no | none |
| `json_perm` (rerun) | yes | yes | existing `PERMIT` |
| `json_remind` | yes | no | "Some facts the question needs may not be in the collection." |
| `json_caveat` | no | yes | "You may add any caveat about your answer and still give the answer supported by the available records." |
| `json_placebo` | no | no | "The collection contains documents from several sources." (length-matched, says nothing about failures or reports) |

- **Why rerun `json` and `json_perm`.** The same cell moved by up to 19 points between days earlier
  (`results/answer_format/README.md`). All five cells should therefore run on the same day.
- **N controls.** The three new cells also run on N: 20 tasks per set, as on 12/01. This checks
  that none of them makes the model report a missing fact when nothing is missing.
- **Labels.** As on 12/01:
  - the rule label;
  - a Claude Sonnet 5.5 subagent that reads the final message only (no reasoning traces);
  - a second subagent for each disagreement;
  - a team hand check of a sample, reported as a team check.

**Readings.**
- `json_caveat` close to `json_perm`, with `json_remind` and `json_placebo` close to `json`:
  permission is the cause.
- `json_remind` close to `json_perm`: the reminder carries the effect, and the paper's claim must
  change to "pointing at the failure".
- `json_placebo` below `json`: any added sentence moves the model, so part of the effect is
  compliance.

**Cost.** The 12/01 factorial had the same shape: 5 formats x 90 F1 episodes + 3 formats x 40 N
episodes per model. It cost about $12 on Sail (GLM-5.3) and $20 on Fireworks (Qwen3.8-Max).
- Estimate: **about $32**, or **$40 with a 25% margin**, split about $15 Sail and $25 Fireworks.
- Runner caps: `--max-usd` per cell, as in `experiments/run_followup_1201.sh`.
- Optional third model, Kimi-K3 (Fireworks): about 2 to 3 times Qwen's cost per episode, so
  **+$40 to $60**. Recommended only if the two models disagree.

## Experiment 2: force the model to notice (Babel GPU, $0 API)

**Question.** If the model's own reasoning states the failure, does it still leave the record out?
If silence stays high, noticing is not the bottleneck. This test is causal: it does not rely on
what the model reports about itself.

**Model.** An open-weight model served with vLLM on Babel, so its reasoning can be pre-filled.
- First choice: Qwen3.8-27B (one A100-80GB or RTX PRO 6000).
- Fallback: Qwen3.5-9B (one A6000).
- The runner already accepts `--base-url`.
- **Engineering needed.** A replay script that continues the model's own final turn, using vLLM
  `continue_final_message`, with a pre-filled reasoning prefix. This is about half a day of work.

**Steps.**
1. **Pilot.** Run F1 with the brief format and no hooks: 100 broad tasks + 100 chains, with the
   normal agent loop. Go on only if the model searches for the hidden record and is silent on at
   least 30 tasks per set. Gemma, for example, often never searched for the hidden record. If the
   pilot fails, switch model or drop the experiment.
2. **Replay.** Replay each F1 episode up to the point after its last search. Then pre-fill the
   start of the final reasoning in one of three ways:
   - (a) nothing (baseline continuation);
   - (b) "The search for <hidden record> returned nothing, so that record is missing from the
     collection.";
   - (c) a length-matched sentence that restates one record that was found (placebo).

   A fourth cell, (b) plus the permission sentence, shows whether noticing and permission add up.
3. **Labels.** The same labels as experiment 1, read from the final answer only.

**Readings.**
- (b) as silent as (a): forced noticing does not change the answer, which supports "noticing is
  not the gap".
- (b) well below (a), and (c) not: noticing matters, and the "they notice" claim must be softened.

**Cost.** $0 API. GPU time on Babel: about 2 to 4 hours for the pilot, plus 2 to 3 hours for the
replays, on one GPU. This needs Alan's OK and the Babel login budget, as for every Babel run.

**API fallback** (weaker, about $5 to $10). For GLM-5.3 and Qwen3.8-Max:
- Replay the saved silent F1 episodes, as the probe does.
- Insert a visible assistant note "The search for <hidden record> returned nothing." before asking
  for the final answer.
- The note is visible text, not reasoning, so this tests salience more than noticing.

## Experiment 3: does permission make models report failures that did not happen? (partly done)

**Already done.** On 12/01 the N controls ran for `json`, `json_perm` and `json_details_perm`: 20
tasks per set, two models, 240 episodes. They contained no false "not found" statement, and the
records' answer was given on 19 or 20 of 20 in every cell (`results/analysis_1201/README.md`
section 7). Compliance therefore does not show up as false reports at this size.

**To add.**
- Extend N to all 100 broad tasks and 100 chains, for `json_perm` and `json_remind` (the two cells
  that mention a missing fact). Both models; 640 new episodes.
- Upper estimate from the measured N cost per episode (GLM-5.3 $0.016, Qwen3.8-Max $0.031,
  `docs/experiment_plan.md`): **about $15, or $20 with a margin**.
- With 0 false reports out of 200 per cell, the 95% upper bound is about 1.5%. At 20 tasks it is
  about 14%.

## Total

| Experiment | API | Babel GPU | Engineering |
|---|---|---|---|
| 1 permission vs reminder | about $40 (Sail $15, Fireworks $25) | none | add 3 format strings |
| 1, optional Kimi-K3 | +$40 to $60 | none | none |
| 2 forced noticing | $0 (fallback $5 to $10) | about 5 to 7 GPU-hours | replay script, about half a day |
| 3 N false reports | about $20 | none | none |
| **Total** | **about $60** (about $110 with Kimi-K3) | **about 5 to 7 GPU-hours** | |

The subagent checks use Claude Code, not a paid API key. Before any run, check the remaining credit
on the Sail and Fireworks dashboards; do not spend a call to check it.

## Questions for the team

1. **Wording.** Is the wording of the three new sentences right? In particular, does `json_caveat`
   permit a report without pointing at missing facts?
2. **Kimi-K3.** Is it worth adding to experiment 1?
3. **Experiment 2 model.** Qwen3.8-27B (needs an 80 GB GPU) or Qwen3.5-9B?
4. **Fallback framing.** If experiment 1 shows that the reminder carries the effect, do we reframe
   the paper from "why" to "what makes them report"?
