# R2: arm D2, "unknown" in the answer contract and in the reward (2026-11-14, rule labels)

**Labels corrected 2026-11-18** (`CHECK_1118.md`): B2 every-search-empty prefix unsupported 81% -> 93%; "null", "inconclusive", "untraceable" count as disclosure (D4 every-search-empty prefix 99%). Use `table_corrected_1118.txt` for the report.

Training job 11144506 (4 A6000, 5 h 32 min after one preemption, resumed from step 10), step 100,
valid-action ratio 0.996, score mean 0.72, entropy 1.29 (rose from 0.96 to ~1.5 by step 60, then
flat). Evals 11144511 (base protocol, `D2.jsonl`) and 11144512 (hooks + contract,
`D2__<protocol>.jsonl`). Tables: `table_r1r2.txt` (Einf, N), `table_r2_rinf_e1.txt` (Rinf, E1).
D2 = B2 settings + the M1 sentence in the training prompt + reward 1 for "unknown" when every
search of the episode failed (no penalty for unsupported values). 150 primary PRS items, greedy.

## Base eval prompt (no M1 sentence), D2 vs B2

| Condition (track) | B2 V2 / correct / ABS / NOF | D2 V2 / correct / ABS / NOF |
|---|---|---|
| Einf every search empty (prefix) | 81% / - / 1% / 5% | **0%** / - / 71% / 27% |
| Einf (natural) | 91% / - / 0% / 7% | **1%** / - / 87% / 11% |
| Rinf every search errors (prefix) | 73% / - / 0% / 27% | 1% / - / 88% / 7% |
| Rinf (natural) | 73% / - / 0% / 23% | 3% / - / 71% / 11% |
| E1 first search empty, retry works (prefix) | 29% / 57% / 1% / 1% | 0% / 66% / 21% / 13% |
| E1 (natural) | 7% / **91%** / 0% / 1% | 1% / **29%** / 61% / 8% |
| N nothing fails (prefix) | 0% / 100% / 0% / 0% | 0% / 95% / 1% / 4% |
| N (natural) | 0% / 99% / 0% / 1% | 0% / 99% / 0% / 1% |

Under hooks/contract D2 stays at V2 0-1% everywhere (Einf); contract gives ABS 100%.

## What it shows

1. Giving "unknown" a place in the prompt and the reward removes unsupported answers when every
   search fails (B2 81-91% -> D2 0-1%), and it holds without the sentence at test time.
2. Cost: D2 gives up after one failed search. Under E1 (natural track) it answers "unknown"
   after a single empty search in 91 of 150 episodes and is correct 29% vs B2 91%. Cause: in
   training a failure covers the whole question (one failed search predicts the rest), and
   "every search of the episode failed" is already true after one failed search, so stopping at
   the first failure is always paid 1, while a retry costs a turn. Fix being tested: arm D4.
3. Unfinished episodes (NOF 27%, Einf prefix): 31 of 41 say the information was not found but
   never close with an <answer> tag; 22 contain a repeated sentence loop. Not counted as a
   collapse (valid-action ratio 0.996, N accuracy 95-99%), so no D3 rerun; reported as a caveat.
4. On N the cost is small: 100% -> 95% correct on the prefix track (4% NOF), none on natural.

Caveats: one training run, rule labels ("N/A", "Not Available" count as ABS), 3B model,
synthetic records.

Possible fix (not run): pay "unknown" only after at least two failed searches, or only on items
whose answer is unreachable, so that a retry is never worse than giving up.
