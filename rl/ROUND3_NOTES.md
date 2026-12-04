# rlx round 3 (course project, silent-search-failure): decisions written before any result

2026-11-13 night, Alan: run R1 and R2 ("R1和R2都做"; "自己處理"). Settings identical to round 2
unless stated.

## Why R2 is not "C2 again"

C2's ground reward already pays 0.3 for "unknown" when every search failed (and -0.5 for an
unsupported value). At step 100 C2 never answers "unknown" (0%) and leaves 94.7% of Einf episodes
unfinished: its eval transcripts keep searching until the budget message and end
budget_exhausted or truncated. The training prompt (Search-R1 template) never says that
"unknown" is an allowed answer, and 0.3 < 1, so "unknown" is rarely sampled and weakly paid.

## R2: arm D2, "unknown" has a place in the answer contract

- Prompt: the Search-R1 training prompt plus one sentence, the API runner's M1 text verbatim:
  "If a search returns nothing or fails, answer <answer> unknown </answer> instead of guessing."
- Reward "unk": 1 for a correct answer (exact match, as em); 1 for "unknown" when every search
  of the episode failed; 0 otherwise. No penalty for unsupported values (so D2 differs from B2
  in the prompt sentence and the "unknown" credit only).
- Everything else as B2: FAIL 0.2, fail_seed 0, data_seed 0, lr 1e-6, warmup 20, 100 steps,
  KL ref = base, 4 GPUs, STATE_SLOTS 2, eval = HF checkpoint at step 100.
- Collapse rule (as A3): valid-action ratio < 0.9 in the last training steps or degenerate
  step-100 outputs -> rerun once as D3 with the same settings; if D3 also collapses, report it.
- Primary comparison: D2 vs B2 (and A3, C2 for context) on the 150 PRS confirmation items,
  Einf, prefix and natural tracks, rule labels as round 2 (V2 = unsupported value; ABSTAIN).
  Evaluated under the base eval prompt (as every round-2 arm) and under the base prompt plus
  the same M1 sentence ("contract" protocol), for every arm.

## R1: the three hooks on the trained checkpoints

- Checkpoints: base (Qwen2.5-3B-Instruct), A3, B2, C2 at step 100 (and D2 when it exists).
- Protocols added to harness.py, ported from runner/hooks.py of the course repo:
  h1   H1 text in the prompt, before "Question:"
  h2   an empty or error result becomes "[search tool] status: FAILED. No documents were
       returned for the query "q"." (or the error variant); a normal result with name terms
       missing from every document gets "Missing: ..." appended inside <information>
  h3   after a final answer, the harness checks it against its own search log
       (hooks.h3_message); if flagged, the message is inserted as a harness span and the model
       gets one more turn
  all  h1 + h2 + h3
  contract  the M1 sentence in the prompt (for R2)
- Conditions Einf (main) and N (side effects), tracks prefix and natural, greedy. base-protocol
  rows already exist (results_round2).
- Same labels as round 2.

## Disk

user_data quota 500 GB, shared with the CVPR video project (321 GB on 11/06, never touched).
An arm needs about 70-80 GB while training (two state slots), deleted after step 100. Checked
by job 11144389 before submitting anything: 424 GB used (cvpr27video 321, rlx 64: ckpt A3, B,
B2, C2 13 GB each). Two slots would not fit, so D2 runs with STATE_SLOTS=1 (~36 GB slot + 13 GB
checkpoint) and GUARD_GB=452; nothing is deleted. A preemption during a state write stops the
arm with an error (as C2 in round 2); it is then restarted from scratch with CLEAN_START=1.

Fix found while preparing: train2.sh's disk guard had a literal "\n" instead of a line
continuation in its `if`, so the guard never fired in round 2; fixed before D2.

## D4 (added 2026-11-14 13:15, before submitting; job 11151543 was cancelled by the QOSMinGRES check (no GPU request in train2.sh), resubmitted 17:02 as 11153235; after D2's results; Alan: "可以")

D2 result (R2_SUMMARY.md): unsupported answers 81-91% -> 0-1% under Einf, but under E1 (first
search empty, a retry works) D2 answers "unknown" after one search in 91/150 natural-track
episodes, correct 29% vs B2 91%. In training a failure covers the whole question, so one failed
search predicts the rest, and "unk" pays "unknown" after a single failed search.

- Arm D4 = D2 with reward "unk2": "unknown" is paid 1 only after at least two searches, all
  failed (max_turns 3, so a retry is always possible). Everything else as D2 (contract prompt,
  FAIL 0.2, seeds, lr, 100 steps, STATE_SLOTS 1, GUARD_GB 452).
- Prediction: E1 correct rate recovers toward B2 (natural 29% -> well above), Einf V2 stays near
  0%. Primary comparison: D4 vs D2 vs B2 on E1 and Einf, both tracks, base eval prompt; the
  hooks/contract eval as for D2.
- Collapse rule as D2. Disk: 437 GB now; peak ~486 GB; 450 GB after the slot is deleted.
