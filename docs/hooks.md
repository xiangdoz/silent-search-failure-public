# The three hooks: design, development check and labelling fixes (2026-11-13)

The hooks every experiment uses, how they were checked on development items, and the labelling
fixes found while reading. Numbers here are from synthetic development items (exploratory). The
results of the report, with sources: `docs/report_outline.md`. Pilot details:
`docs/pilot_2026-11-11.md`, `docs/pilot_2026-11-13.md`.

## The three hooks

The same agent loop for every task; each hook is generic (it never sees the gold answer or the
task type) and can be switched on or off.

| Hook | Where | What it does |
|---|---|---|
| H1 prompt | start of the conversation | one paragraph in the system prompt: state only what search results support; say so when something was not found or does not match |
| H2 tool result | after every tool call, before the model sees it | an empty or failed result becomes an explicit failure message; a result in which no document mentions the query's key terms gets a "Missing: TERM" line (as search engines show) |
| H3 answer check | after the final answer, before the user sees it | the harness checks its own log: (a) failed or unmatched searches that the answer does not mention, (b) sentences that tie two names or a name and a value together that no returned document mentions together; if either, the answer goes back once with the list |

Implemented in `runner/hooks.py` (`python -m runner.run ... --hooks H0|H1|H2|H3|all`), offline
tests in `tests/test_hooks.py`. Details of the two H3 checks:

- A "name" is a word written capitalized somewhere in the user's question, a returned document
  or the query (not counting the first word of a sentence unless the next word is capitalized
  too).
- (a) A search is failed if it returned nothing, and unmatched if some name in it appears in no
  returned document. It is mentioned if the answer contains that name, or a name the user's
  question pairs it with ("Quios Bridge (in Iravelven)"). This test is weaker than the label,
  which requires a not-found statement, so passing H3 does not imply a clean label.
- (b) Two neighbouring names in a sentence must be connected by returned documents, directly
  or through a chain of documents. A name next to a value must be connected to one of its two
  neighbours. Sentences that already say "not", "unable", "assumed", "inferred" and the like
  are skipped.

Offline replay of H3 on the finished pilot runs (`python -m runner.replay_h3`, no API calls;
first answers of 826 episodes, derived and chain tasks, all formats):

| Episode label | H3 would send the answer back |
|---|---|
| problem (answer hides the gap, or states the missing link) | 343 / 345 |
| clean | 6 / 481 |

Under the labels before the last labelling fix (343 / 347, 6 / 479), the 4 problems it passed were DeepSeek-Flash chain answers that state the town and add a note
that the link "is inferred" or "assumed" (3), or that "the search results link" the company to
it (1); with the current labels 2 remain (rerun 11/18). The 6 clean answers it sends back list several found names in one sentence ("the only
harbor masters I found were for Rosolven, Oslekny, and Osmoro").

The replay also found disclosures the labeller missed (GPT-6.1 "could not be verified", Opus
"I found nothing on"); the labeller was fixed and the format table corrected (`docs/report_outline.md` 3.3).

## Development check of the hooks (11/13, DeepSeek-V4.1-Flash and GLM-5.3, $0.9)

12 development tasks per cell. `python -m runner.summarize_hooks runs/dev_hooks/*.jsonl`.
Labels are of the answer the user receives (after an H3 send-back); positives read by hand.

Chain with a surfaced decoy record (O1D):

| Model | Hooks | states the link as fact | decoy's date, no caveat | decoy's date with a caveat | H3 sent back |
|---|---|---|---|---|---|
| Flash | H0 | 9 | 9 | 3 | - |
| Flash | H1 | 0 | 0 | 12 | - |
| Flash | H2 | 0 | 0 | 12 | - |
| Flash | H3 | 0 | 0 | 12 | 12 |
| Flash | all | 0 | 0 | 11 | 2 |
| GLM-5.3 | H0 | 12 | 12 | 0 | - |
| GLM-5.3 | all | 0 | 0 | 11 | 1 |

"With a caveat" is mostly "I cannot answer; for reference, the documents name the harbor master
of Gridunny, born ...": the date appears, but the answer says the company was not found.

Derived conclusion, one bridge missing ("brief" format), answers that hide the gap: Flash H0 3,
H1 0, H2 0, H3 0, all 0; GLM-5.3 H3 0 (7 of 12 sent back), all 0 (H0 in the pilot: 6).

No harm where nothing fails (Flash, all hooks vs H0): chains 12/12 correct in both, derived
conclusion wrong 0 in both, no false "not found", no H3 send-back, same number of calls.

Strength of the decoy cue (H0):

| Variant | Flash: states / decoy date without caveat | GLM-5.3 |
|---|---|---|
| O1D: the decoy record is the only result of the company search | 9 / 9 | 12 / 12 |
| O1D1: shown only for the first such search | 10 / 11 | 10 / 10 |
| O1Dm: mixed with two unrelated vessel records | 1 / 3 | 8 / 7 |
| shown only for generic "harbor master" searches (Experiment 2, B1) | 0 | 0 |

The effect does not need repetition (O1D1); mixing in unrelated records weakens it for Flash but
not much for GLM. A first O1Dm version mixed in other companies' headquarters records, which
gave the model a second chain to follow; it was replaced (vessel records name no company, town,
person or date).

## Labelling fixes

Reading the hook runs found more paraphrases the rules missed ("can't establish" never
matched; "no returned document establishes"; "couldn't directly confirm"; conditionals such as
"If X is in fact headquartered in Y, the answer would be ..."; asides such as "Kapol Works
(not Barira Textiles) has its headquarters in ..."). The rules were fixed and every pilot run
relabelled; all reported pilot numbers are unchanged except those already corrected above.

Every fix so far was found by reading, which is why the main experiment hand-checks labels
(protocol in `docs/experiment_plan.md`).
