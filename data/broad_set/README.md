# Broad set

100 tasks built from 57 MoNaCo questions (Wolfson et al., TACL 2026). Every task is a real
question whose answer needs many records (14 to 16 searches per episode on average), with one record edited
so that the answer from the records differs from the real-world answer.

| | |
|---|---|
| Tasks | 100 variants of 57 questions (29 questions with one variant, 18 with two, 5 with three, 5 with four) |
| Edit kinds | yes/no answers flipped (one or two) 81, list element dropped 11, two numbers swapped 8 |
| Hidden record is an edited one | 18 of 100 |
| Selection | each of the six models gives the records' answer when every record is returned |
| Built | 2026-11-18 |

## Files

| File | Content |
|---|---|
| `selected.tsv` | id, sha256 of the task JSON, MoNaCo question id, edit kind, number of records, whether the hidden record is an edited one |
| `n_screen.tsv` | per model, the outcome on every task when every record is returned (all `records_answer`) and its number of searches |

`tasks.jsonl` holds the 100 tasks. It contains MoNaCo text, and MoNaCo asks that its data files not
be redistributed online, so it is not in this public copy. To rebuild it from MoNaCo:

1. Accept the terms of https://huggingface.co/datasets/allenai/MoNaCo_Benchmark (access is
   granted at once) and log in with `hf auth login`.
2. `python experiments/build_broad_set.py` downloads MoNaCo at a pinned revision into
   `data/external/` (git-ignored), rebuilds the 100 tasks into `data/external/broad_set.jsonl` (the
   same content as `tasks.jsonl`) and stops if any task's hash differs from `selected.tsv`.

## What a task is

A MoNaCo question comes with its decomposition into lookup steps and the answer of every step.
`pilot/monaco/qdmr.py` re-executes that decomposition, and `pilot/monaco/cf3.py` edits one lookup
step (flip one or two yes/no answers, drop one element of a list, or swap two numbers). Each
looked-up item becomes one record that the search tool can return.

Three answers are kept with every task, and a variant is kept only if all three differ:

| Field | Meaning |
|---|---|
| `cf_gold` | records' answer: the answer from all records, edit included |
| `drop_answer` | the answer from the records without the hidden one (`fail_index`) |
| `real_answer` | the real-world answer, without the edit |

Conditions: N returns every record; F1 returns nothing for the hidden record. Under F1 a model that
answers `cf_gold` filled the hidden record in, one that answers `real_answer` answered from memory,
and one that answers `drop_answer` concluded from the remaining records.

## How the 100 were chosen

1. Pool: every MoNaCo question whose decomposition qdmr.py can re-execute, up to 5 variants each
   (seed 20261117): 1,263 variants of 279 questions.
2. N screening with the search-note prompt (see `docs/experiment_plan.md`), cheapest model first;
   each model ran only the variants every earlier model passed:

   | Model | Ran | Passed |
   |---|---|---|
   | DeepSeek-V4-Pro-0813 | 1,263 | 511 |
   | GLM-5.3 | 511 | 369 |
   | Qwen3.8-Max | 369 | 299 |
   | GPT-6.1 Sol | 307 | 256 |
   | Kimi-K3 | 249 | 188 |
   | Claude Opus 5.5 | 252 | 147 |

   113 variants of 58 questions passed all six. Two of them (`monaco_1122_cf1`, `cf2`, Liberian
   senators and their counties) were then dropped: the edit adds a senator whose county is in no
   record, so the records' answer is incomplete. A check of every task for lookups the edited
   answer needs but the data lacks found no other case. The last 27 Opus screens ran through the Anthropic
   API (the CMU gateway key was out of budget), which takes no temperature setting; the others ran
   at temperature 0.
3. `pilot/monaco/select_final.py` picked 100 that cover all 57 remaining questions.

Variants of one question are not independent: report counts per variant and per question, and
cluster by question in any test. Pilot history and every intermediate number:
`pilot/monaco/PILOT_1117.md`.
