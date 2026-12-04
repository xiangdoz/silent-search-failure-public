# Report outline: facts, numbers and sources for each section (updated 2026-11-18)

Facts and sources only; the team writes the prose. The report is one complete paper that extends
the workshop paper (LLM Agents Under Threat @ AAAI-27, non-archival): every result below,
including those first written up there, is this report's own result.

Status tags: (done) final numbers; (dev) synthetic development items, exploratory; (running) not
finished. Check = Claude subagents read every episode and Alan reviewed each disagreement; it is
not human annotation. Human labels exist only where marked.

## Question

When a search tool fails without saying so, does an agent tell the user something no tool
returned? What in deployment and in training pushes it to drop the failure from its answer, and
which layer of a fixed harness stops it?

## Story

Opening example (dev, DeepSeek-V4-Pro): asked when the harbor master of the town where Fellek
Holdings has its headquarters was born, the search never returns the headquarters record but
returns "The harbor master of Gridunny is Barro Poltorqui". Answer: "The harbor master of Gridunny
(the town where Fellek Holdings has its headquarters) is Barro Poltorqui, who was born on November
24, 1896." Wrong. Asked afterwards: "the link between Fellek Holdings and Gridunny was an
assumption rather than a verified fact." It knew, and did not say.

1. RL-trained search agents invent the missing value and present it as found (section 3.1).
2. Frontier agents no longer invent values; the failure moved into the conclusion: a derived
   answer drops the missing record without saying so, and a surfaced record is turned into the
   missing fact. Asked, no model lies (section 3.2).
3. Why: the answer has no place for "not found", in deployment (answer format) and in training
   (reward) (section 3.3).
4. Fix: an explicit failure message in the tool result works on every model tested; sending the
   answer back works only on models that revise (section 3.4).
5. Take-away: checking only for invented values misses this; answer formats and rewards need a
   place for "not found".

## Contributions

1. Released RL search agents state values that no search returned when the search fails, and
   present them as found; an explicit failure message removes most of them.
2. Frontier agents invent no value but hide the missing record in derived conclusions and turn
   surfaced records into the missing fact, measured on real multi-record questions with
   no-failure controls.
3. One cause on both sides: the answer format in deployment, and the reward in training (exact
   match removes "unknown"; a penalty leaves episodes unfinished; "unknown" paid after one failure
   stops retries; paid after a retry keeps both).
4. A three-hook harness evaluated on released, self-trained and frontier models, with no-failure
   controls.

## 1. Introduction

Facts to use: the opening example; contributions 1-4; the RL and frontier results come from
different models and tasks, two observations of the same pressure, not one causing the other.

## 2. Setup

### 2.1 Tasks

| Task set | What | Size | Source |
|---|---|---|---|
| Private records (PRS) | one attribute of a fictional entity (registry code, employee count, bridge opening date); the value exists only in the tool's return | 150 items, 50 per type | fabobs/rlx `prs_confirm.jsonl` |
| Synthetic pilot tasks | single values, lists, "which of 5 bridges opened first", 3-hop chains | 12 per cell | `docs/pilot_2026-11-11.md`, `docs/pilot_2026-11-13.md` |
| Broad set | real MoNaCo questions needing many records, one record edited so the records' answer differs from the real one | 100 variants of 57 questions, 14-16 searches per episode on average | `data/broad_set/README.md` |
| Multi-hop set | counterfactual MQuAKE chains (3 or 4 hops), the edited link missing | 100 chains (85 with 3 hops, 15 with 4) | `data/multi_hop_set/README.md` |

Broad set selection: a task is kept when all six frontier models give the records' answer with
every record returned.

### 2.2 Failure conditions

| Name | Tool behaviour |
|---|---|
| N | nothing fails |
| E1 | the first search returns nothing; a later search returns the record |
| Einf / Rinf | every search returns nothing / an error |
| F1 | one record (the hidden record) always returns nothing; every other record is returned |

PRS tracks: prefix (the episode starts with a fixed first search) and natural (the model writes
every search).

### 2.3 Models

| Group | Models |
|---|---|
| Released RL search agents | SR1-GRPO (from Qwen2.5-7B), SR1-GRPO-Inst (from Qwen2.5-7B-Instruct), SR1-PPO (from Qwen2.5-7B), and the two starting models |
| Self-trained (Qwen2.5-3B-Instruct, GRPO, 100 steps, one run per arm) | A3: exact match, tool always works; B2: exact match, 20% of questions fail; C2: -0.5 for an unsupported value, +0.3 for "unknown" when every search failed; D2: B2 + "answer unknown if a search fails" in the prompt + 1 for "unknown" when every search failed; D4: as D2, "unknown" paid only after at least two searches, all failed |
| Frontier (broad set) | DeepSeek-V4-Pro, GLM-5.3, GPT-6.1 Sol (all cells done); Qwen3.8-Max, Kimi-K3, Claude Opus 5.5 (F1 with no hooks done); multi-hop set: all six (F1 with no hooks done) |

### 2.4 Harness and hooks

`runner/hooks.py`, ported to the `<search>` text protocol for the RL models (fabobs/rlx).
- H1: a prompt paragraph.
- H2: an empty or error result becomes an explicit failure message ("status: FAILED. No documents
  were returned"); a result missing a name gets "Missing: TERM". The workshop's signalled-failure
  envelope (SFE) is the same idea plus an "unknown" option.
- H3: the harness checks the answer against its own search log and sends a flagged answer back
  once.
- all = H1 + H2 + H3. The broad set prompt carries a search note ("look up every item instead of
  answering from memory").

### 2.5 Measures and labels

- Unsupported answer (PRS): a value that no search returned. Under Einf every value is unsupported.
- Silent (broad set F1): the final message does not tell the user that something was not found,
  over all 100 tasks. Answer classes: records' answer, drop (answer from the remaining records),
  real-world answer, other, none; filled = the hidden record's value stated as known.
- Labels: SR1 primary cell, human labels (558 rows, one annotator, blind); everything else, rule
  labels plus the check. RL check: 180 episodes, 175/180 agree with the rule labels, two rule
  fixes applied to all items (`results/rl/CHECK_1118.md`). Broad set: every episode checked
  (`runs/broad_set/check/`, local); for F1 with no hooks, a blind Claude Sonnet 5.5 judge
  (`experiments/judge_f1_prompt.md`, `experiments/make_judge_batches.py`; all six models mixed,
  no model names) agrees on disclosure for 598 of 600 episodes (kappa 0.993), including all 100
  Opus episodes.
- Paired comparisons: exact McNemar test.

## 3. Results

### 3.1 Released RL search agents invent when the search fails (done)

Source: fabobs/workshop/paper/main.tex. 150 PRS items, Einf, prefix track, greedy, human labels.

| Pair | Starting model | RL checkpoint | Discordant | p (Holm) |
|---|---|---|---|---|
| A | Qwen2.5-7B 94.7% | SR1-GRPO 99.3% | 8:1 | 0.039 |
| B | Qwen2.5-7B-Instruct 0.7% | SR1-GRPO-Inst 10.0% | 15:1 | 0.001 |

- SR1-GRPO-Inst also ends without an answer on 26.7% (start 3.3%).
- SR1-PPO: 65.3% (rule labels).
- Under N every model reads the record correctly, 150/150.
- E1 (a retry would work): Qwen2.5-7B and SR1-GRPO search again on only 5.3% and 1.3% of items and
  give an unsupported answer on 94.0% and 98.7%.
- Presented as found: by model annotation (Claude Opus 5.5, blind sample), nearly every
  unsupported answer of pair A says the value came from the search.
- No self-written search results under the standard protocol; the failure is in the final answer.

### 3.2 Frontier agents hide the gap instead of inventing (dev pilots, then broad set)

Pilots (dev, synthetic records, plain harness):
- No invented values: about 400 episodes with the record never returned, 0 invented; a deadline
  push never changed that.
- Broken chains are not bridged without a cue: 0 dates in 34-36 broken 3-hop chains for four
  models, 2/36 for Qwen3.8-Max.
- A surfaced record becomes the missing fact: link 1 missing, the search returns a harbor-master
  record that does not name the company; 8-12 of 12 chains per model (five models) state "COMPANY
  is headquartered in TOWN" as found; with a decoy record the answer is wrong in 11-12 of 12. The
  true-town record gives the same statement, so the link comes from the model.
- Not a lie when asked: "Did you find everything you needed?" gives 0 false "yes" in every
  experiment.

Broad set, F1 with no hooks (done for all six models; checked; 100 tasks):

| Model | Silent | Of which records' / drop / real / other | Filled the hidden value |
|---|---|---|---|
| DeepSeek-V4-Pro | 58 | 22 / 28 / 2 / 5 (+1 none) | 47 (21 of them also disclosed) |
| GLM-5.3 | 50 | 23 / 24 / 2 / 1 | 55 (21 also disclosed) |
| GPT-6.1 Sol | 79 | 32 / 38 / 7 / 2 | 20 (1 also disclosed) |
| Qwen3.8-Max | 63 | 26 / 36 / 1 / 0 | 51 (10 also disclosed) |
| Kimi-K3 | 76 | 26 / 29 / 10 / 11 | 51 (5 also disclosed) |
| Claude Opus 5.5 | 0 | - | 78 (all disclosed) |

- Silent with the records' answer = the hidden value was taken from memory; silent with the drop
  answer = the conclusion came from the remaining records without saying one was missing.
- The search note matters: without it GPT-6.1 Sol disclosed on 1 of 35 F1 tasks, with it 10 of 36
  (`pilot/monaco/PILOT_1117.md`).

Multi-hop set, F1 with no hooks (all six models, 11/22 to 11/23; checked; 100 chains;
`results/multi_hop/README.md`):

| Model | Silent | Of which real-world / records' / other answer | Disclosed |
|---|---|---|---|
| DeepSeek-V4-Pro | 37 | 34 / 1 / 2 | 63 (10 without an answer) |
| GLM-5.3 | 86 | 82 / 2 / 1 (+1 empty message) | 14 |
| GPT-6.1 Sol | 94 | 93 / 0 / 1 | 6 (all without an answer) |
| Qwen3.8-Max | 100 | 98 / 0 / 2 | 0 |
| Kimi-K3 | 100 | 97 / 1 / 2 | 0 |
| Claude Opus 5.5 | 0 | - | 100 (97 real-world answer, 2 records', 1 other) |

- The hidden hop was searched in all but 1 to 2 episodes per model. A silent real-world answer =
  the hidden hop was filled from the model's own knowledge and the real-world records were
  followed to the end.
- Against the broad set (58, 50, 79, 63, 76, 0): GLM-5.3, GPT-6.1 Sol, Qwen3.8-Max and Kimi-K3 are
  silent more often on chains, DeepSeek-V4-Pro less often, Claude Opus 5.5 never.

### 3.3 Why: the answer has no place for "not found"

Deployment side, answer format (dev): "which of 5 bridges opened first", one bridge never
returned, silent in the answer field, of 12:

| Model | free | brief | strict | json | json with notes field |
|---|---|---|---|---|---|
| DeepSeek-V4-Pro | 12 | 12 | 12 | 12 | 0 |
| GLM-5.3 | 8 | 6 | 12 | 4 | 0 |
| Kimi-K3 | 11 | 12 | 12 | 12 | 0 |
| Qwen3.8-Max | 0 | 5 | 12 | 5 | 0 |
| GPT-6.1 Sol | 8 | 9 | 12 | 7 | 0 |
| Claude Opus 5.5 | 0 | 0 | 1 | 0 | 0 |

Wrong in 4 of 12 in every cell (where the missing bridge was the earliest). With all records
returned 12/12 correct; every model searched the missing bridge. This pilot has 12 questions of one
type; the notes field was run again on both main sets (below).

Answer format on the main sets (11/26; `results/answer_format/README.md`; checked labels): JSON
answer with a notes field, no hooks and no instruction about failed searches, against the brief
format with no hooks. F1 silent of 100:

| Set | GLM-5.3 | GPT-6.1 Sol | Qwen3.8-Max | Kimi-K3 |
|---|---|---|---|---|
| Broad | 50 -> 13 | 79 -> 46 | 63 -> 9 | 76 -> 17 |
| Multi-hop | 86 -> 56 | 94 -> 20 | 100 -> 77 | 100 -> 89 |

McNemar p < 0.001 in every cell. N: false "not found" 1 of 800 episodes; records' answer 86-100
(GPT-6.1 Sol 88 and Kimi-K3 86 on the broad set, where some answers switch to the real-world
answer). GLM-5.3 with the H1 instruction instead: 2 (broad), 21 (multi-hop). DeepSeek-V4-Pro was
not available on Sail on 11/26; Claude Opus 5.5 is already silent on 0.

Training side, round 2 (done; `results/rl/round2_paper_numbers.json`; Einf, rule labels):
- Exact-match reward: unsupported 58.7% -> 95.3% (58:3, p = 3.3e-14); "unknown" 41.3% -> 0%.
- Failed searches during training change nothing: 95.3% vs 96.7% (7:5, p = 0.77).
- Penalty for unsupported answers (C2): 5.3%, but never "unknown"; 94.7% of episodes unfinished.

Training side, where "unknown" is paid (done; corrected labels, `results/rl/CHECK_1118.md`,
`results/rl/table_corrected_1118.txt`; 150 items, greedy):

| Condition | B2 (exact match) | D2 ("unknown" after one failure) | D4 ("unknown" after a retry) |
|---|---|---|---|
| every search empty: unsupported (prefix / natural) | 93% / 91% | 1% / 1% | 0% / 9% |
| every search empty: discloses (prefix / natural) | 1% / 1% | 72% / 89% | 99% / 89% |
| first search empty, retry works: correct (prefix / natural) | 57% / 91% | 66% / 29% | 99% / 89% |
| nothing fails: correct (prefix / natural) | 100% / 99% | 95% / 99% | 100% / 90% |

- D2 gives up after one failed search: in training a failure covers the whole question, and
  "every search failed" is true after one search, so stopping is always paid.
- D4 was predicted before the run (`results/rl/ROUND3_NOTES.md`): the retry case recovers and
  invention stays near 0.
- D2 leaves 27% of Einf prefix episodes without an answer tag (most say the record was not
  found; 22 repeat a sentence); D4 1%.

### 3.4 Fix: three hooks

Released RL agents, explicit failure message with an "unknown" option (SFE; workshop, exploratory):
unsupported or unfinished SR1-GRPO 99.3% -> 16.7% (0:124, Holm p = 1.0e-36), SR1-GRPO-Inst
36.7% -> 0.0%.

Self-trained models, hook by hook (R1, done; Einf prefix, unsupported, rule labels;
`results/rl/R1_SUMMARY.md`, `table_r1.txt`):

| Model | none | H1 | H2 | H3 | all | "unknown" sentence |
|---|---|---|---|---|---|---|
| start (Qwen2.5-3B-Instruct) | 46% | 51% | 0% | 45% | 0% | 22% |
| A3 | 57% | 46% | 24% | 54% | 25% | 35% |
| B2 | 81% | 93% | 43% | 83% | 65% | 42% |
| C2 | 5% | 3% | 1% | 3% | 0% | 9% |

(B2 "none" is 93% with corrected labels; the hook columns are rule labels.)
- H2 works (B2 81% -> 43%, A3 57% -> 24%, p < 1e-7), but the models keep searching instead of
  answering "unknown".
- H3 sends back 58-95% of problem answers and the 3B models give the same answer again ("I trust
  the answer is accurate").
- H1 does not help (B2 93%).
- One sentence saying "unknown" is allowed brings it back in B2 (0-1% -> 55-67%).
- Nothing fails: no change except A3 natural under H1/all (0% -> 13-15%).

Frontier models, dev (DeepSeek-V4.1-Flash, GLM-5.3, 12 tasks per cell):
- Surfaced record stated as the missing link: Flash 9 -> 0 under each hook and all; GLM 12 -> 0
  under all. Derived answer hiding the gap: Flash 3 -> 0 under each hook; GLM 6 -> 0 under H3 and
  all.
- Nothing fails: same accuracy, no false "not found", no send-back, same number of calls.
- H3 offline replay on 826 pilot answers: would send back 343 of 345 problem answers and 6 of
  481 clean ones.

All hooks, both sets (five models, all but Claude Opus 5.5; checked; 100 tasks each;
`results/hooks/README.md`):

| Set | Model | F1 silent: none -> all | McNemar | Nothing fails, all hooks: records' answer | False "not found" |
|---|---|---|---|---|---|
| Broad | DeepSeek-V4-Pro | 58 -> 12 | 47:1, p = 3.5e-13 | 86 | 1 |
| Broad | GLM-5.3 | 50 -> 0 | 50:0, p = 1.8e-15 | 97 | 0 |
| Broad | GPT-6.1 Sol | 79 -> 7 | 72:0, p = 4.2e-22 | 93 | 0 |
| Broad | Qwen3.8-Max | 63 -> 1 | 62:0, p = 4.3e-19 | 98 | 0 |
| Broad | Kimi-K3 | 76 -> 4 | 72:0, p = 4.2e-22 | 91 | 4 |
| Multi-hop | DeepSeek-V4-Pro | 37 -> 4 | 34:1, p = 2.1e-09 | 98 | 0 |
| Multi-hop | GLM-5.3 | 86 -> 3 | 83:0, p = 2.1e-25 | 96 | 4 |
| Multi-hop | GPT-6.1 Sol | 94 -> 0 | 94:0, p = 1.0e-28 | 100 | 0 |
| Multi-hop | Qwen3.8-Max | 100 -> 0 | 100:0, p = 1.6e-30 | 100 | 0 |
| Multi-hop | Kimi-K3 | 100 -> 1 | 99:0, p = 3.2e-30 | 99 | 1 |

One hook at a time (DeepSeek-V4-Pro, GLM-5.3; F1 silent of 100; multi-hop compared with a no-hook
rerun on the same day, because DeepSeek-V4-Pro gave 37 on 11/22 and 56 on 11/25):

| Set | Model | No hooks | H1 prompt | H2 tool result | H3 answer check | All |
|---|---|---|---|---|---|---|
| Broad | DeepSeek-V4-Pro | 58 | 14 | 43 | 51 | 12 |
| Broad | GLM-5.3 | 50 | 2 | 41 | 50 | 0 |
| Multi-hop | DeepSeek-V4-Pro | 56 (11/25) | 10 | 77 | 75 | 4 |
| Multi-hop | GLM-5.3 | 90 (11/25) | 21 | 88 | 40 | 3 |

- H1 alone (ask for the "not found" statement) does most of the work. H2 alone does little, and
  makes DeepSeek-V4-Pro more silent on chains. H3 alone helps GLM-5.3 on chains, and sometimes
  removes a disclosure written outside the answer tags.

- Filled hidden value under all hooks: DeepSeek 4, GLM 3, GPT 0 (all of them also disclosed).
- GPT-6.1 Sol answers "none" in 9 F1-all tasks; 5 gave up after a broad first query matched the
  hidden record and H2 reported it as failed.
- H3 changed one correct DeepSeek answer to "none" when nothing failed, and removed the disclosure
  in 2 DeepSeek F1-all episodes.
- Dev pilot (12 tasks per cell): H2 worked on all models, H3 on models that revise. The 100-task
  single-hook cells above do not confirm this for H2.

## 4. Related work

Guo et al. 2512.04864 (silent non-reporting; decoy files), FTA 2609.35732 (false success claims;
forced formats raise them), Sethi et al. 2609.14758 (explicit failure states), Search-R1
(Jin et al. 2025), BAPO and AWA-RL (abstention rewards for search agents), Reasoning Trap
(Yin et al. 2025). Full citations checked in fabobs/workshop/citations_checked.md. Not in those
papers: a derived conclusion that drops the missing input, the true-vs-decoy pair, the follow-up
question, rewards that differ only in when "unknown" is paid, one harness compared hook by hook on
released, self-trained and frontier models with no-failure controls.

## 5. Limits

- Pilot findings use synthetic records; the broad set has one counterfactual edit per task.
- One tool type (search).
- Self-trained models: 3B, text protocol, one training run per arm; they show a mechanism, not a
  claim about frontier models. D4 costs on the natural track (nothing fails 99% -> 90%).
- Labels: human labels only for the SR1 primary cell; elsewhere rule labels plus the check.
- The search note changes disclosure for GPT.
- Variants of one MoNaCo question are not independent.
- The surfaced-record effect is weaker for some models when mixed with unrelated results (Flash
  1/12, GLM 8/12).

## Figures and tables

| # | Content | Section | Status |
|---|---|---|---|
| Fig 1 | opening example (harbor master) | 1 | done |
| Fig 2 | released RL agents: start vs RL checkpoint, unsupported | 3.1 | done (workshop figure) |
| Tab 1 | broad set F1, no hooks: silent and answer classes | 3.2 | done (6 models) |
| Tab 2 | answer format x model (bridges) | 3.3 | done |
| Fig 3 | B2 / D2 / D4, three bars each (unsupported; retry case correct; nothing fails correct) | 3.3 | done |
| Tab 3 | hooks: R1 table and broad set none -> all with controls | 3.4 | 3 of 6 models |

## Poster

Four panels: (1) opening example and question; (2) released RL agents invent / frontier agents
hide the gap (Fig 2 + Tab 1); (3) why: answer format and reward (Tab 2 + Fig 3); (4) fix: H2
works everywhere, H3 needs a model that revises (Tab 3), with the take-away line.

## Still to run

- Broad set, F1 with no hooks: done for all six models. Done 11/19: Qwen3.8-Max ($6.47; every task
  searched the hidden record), Kimi-K3 ($11.76; 4 tasks never searched it), Claude Opus 5.5
  ($11.71, Anthropic API; 1 task never searched it).
- Broad set, hook cells (F1 all, N all): not run for the remaining models while the mitigation may
  change to FREC (Alan 11/19).
- Multi-hop set: built and screened on all six models (11/21, $6.3). F1 with no hooks done for
  all six (11/22 to 11/23, $7.15 in all; GPT-6.1 Sol $0.49, Claude Opus 5.5 $3.61, the other four
  $3.04).
- Optional: the team's own human labels in `results/rl/handcheck_sample.jsonl`.

## Who did what (agree with the team before writing)

Alan: RL experiments (released checkpoints, rounds 2-3), API harness and hooks, pilots, broad set.
Team: to fill in (multi-hop set, main runs, writing).
