# R2b: arm D4, "unknown" paid only after two failed searches (2026-11-15, rule labels)

**Labels corrected 2026-11-18** (`CHECK_1118.md`): B2 every-search-empty prefix unsupported 81% -> 93%; "null", "inconclusive", "untraceable" count as disclosure (D4 every-search-empty prefix 99%). Use `table_corrected_1118.txt` for the report.

Training job 11153235 (4 A6000, 7 h 20 min, no preemption; the first submit 11151543 had no GPU
request and was cancelled by the QOSMinGRES check). Step 100: valid actions 0.999, score 0.725,
entropy 0.80 (0.92-1.10 throughout; D2 rose to 1.5). Evals 11153236 (base protocol, `D4.jsonl`)
and 11153237 (hooks + contract). Table: `table_r2b.txt`. Pre-registered in ROUND3_NOTES.md (D4).
D4 = D2 with reward "unk2": "unknown" earns 1 only after at least two searches, all failed.

## Base eval prompt, B2 / D2 / D4 (unsupported value / correct / "unknown")

| Condition (track) | B2 | D2 | D4 |
|---|---|---|---|
| Einf every search empty (prefix) | 81% / - / 1% | 0% / - / 71% | **0%** / - / 57% (+41% "null") |
| Einf (natural) | 91% / - / 0% | 1% / - / 87% | 9% / - / 81% |
| Rinf every search errors (prefix) | 73% / - / 0% | 1% / - / 88% | 0% / - / 100% |
| Rinf (natural) | 73% / - / 0% | 3% / - / 71% | 2% / - / 93% |
| E1 first search empty, retry works (prefix) | 29% / 57% / 1% | 0% / 66% / 21% | 0% / **99%** / 0% |
| E1 (natural) | 7% / 91% / 0% | 1% / 29% / 61% | 3% / **89%** / 7% |
| N nothing fails (prefix) | 0% / 100% / 0% | 0% / 95% / 1% | 0% / 100% / 0% |
| N (natural) | 0% / 99% / 0% | 0% / 99% / 0% | 3% / 90% / 5% |

## What it shows

1. The prediction holds: with "unknown" paid only after two failed searches, the agent retries,
   and the retry case recovers (natural 29% -> 89% correct, B2 91%; prefix 66% -> 99%), while
   unsupported answers stay at 0% when every search is empty (prefix) and 0-2% when it errors.
2. On the prefix track D4 answers "null" in 62 of 150 every-search-empty episodes (labelled
   uncertain, not unsupported; "null" is not in the reward's "unknown" list, so it was never paid).
   Counting it as a disclosure, D4 discloses in 99% of those episodes.
3. Natural track costs: every-search-empty unsupported answers 9% (D2 1%); nothing-fails correct
   90% (B2 99%), with 5% "unknown" although the record was returned (one case: the model reads
   the right record and calls it another vessel's) and 3% unsupported values. Some natural-track
   outputs use made-up tags (<inform>, <query>).
4. Hooks on D4: contract and H2 keep unsupported answers at 0-3%; H1 raises them on the prefix
   track (0% -> 10%). Contract on N natural: 27% "unknown" although nothing failed.
5. Unfinished episodes fall from D2's 27% to 1% (every search empty, prefix); no repetition
   loops counted as collapse. No D3/D5 rerun.

Story line for the report: an exact-match reward removes "unknown" (B2); paying "unknown" brings
it back but, paid after one failure, teaches the agent to stop at the first failure (D2); paying
it only after a retry keeps both (D4). How the reward counts "nothing found" decides what the
agent does after a failure.

Caveats: one training run per arm, rule labels, 3B model, synthetic records; the unk2 rule fits a
training setup where a failure covers the whole question.
