# Significance tests added for the report (11/26)

Offline, from saved episodes and checked labels; no model calls.

## RL reward arms: paired exact McNemar (`rl_rewards.txt`)

`python -X utf8 experiments/rl_labels.py && python -X utf8 experiments/stats_rl_rewards.py`

- Labels (12/02): one per-episode file, `results/rl/labels_final.jsonl`, written by
  `experiments/rl_labels.py`: rule labels (`pilot/analyze.episode_vars`) plus the two fixes of
  `results/rl/CHECK_1118.md`, applied through explicit answer lists. Its table,
  `results/rl/table_final.txt`, reproduces every number in Figure 3 and every cell of
  `results/rl/table_corrected_1118.txt` except B2/Einf/natural disclosure (0% vs 1%, see
  `results/rl/README.md`), and the tests read the same file. (Before 12/02 the tests re-implemented the
  second fix with a regular expression and differed by up to 2 points, e.g. D2 disclosure 71 vs 72.)
- Episodes: base protocol, 150 PRS items, `runs/rl/round2/{base,B2,C2}.jsonl`,
  `runs/rl/round3/{D2,D4}.jsonl`, and `runs/rl/round3/B2__contract.jsonl` (B2 + the test-time
  sentence). Pairs share the item id, condition and track.

Results used in the report (Einf unless stated; counts are A-only : B-only):

| Comparison | A | B | Discordant | p |
|---|---|---|---|---|
| Unsupported, prefix: B2 vs C2 | 93 | 5 | 131:0 | 7.3e-40 |
| Unsupported, prefix: B2 vs D2 | 93 | 1 | 138:0 | 5.7e-42 |
| Unsupported, prefix: B2 vs D4 | 93 | 0 | 139:0 | 2.9e-42 |
| Discloses, prefix: D2 vs D4 | 72 | 99 | 1:41 | 2.0e-11 |
| E1 natural, correct: D2 vs D4 | 29 | 89 | 5:95 | 1.3e-22 |
| E1 natural, correct: B2 vs D4 | 91 | 89 | 16:12 | 0.57 |
| N natural, correct: B2 vs D4 | 99 | 90 | 14:1 | 0.00098 |

## Broad set, clustered by source question (`broad_clustered.txt`)

`python -X utf8 experiments/stats_broad_clustered.py`

The 100 broad tasks are variants of 57 MoNaCo questions. For each comparison (same model, F1, checked
labels from `experiments/summarize_hooks.py`), the script sums the silent difference per source
question and reports a two-sided sign-flip permutation test over the 57 per-question differences
(200,000 random flips, seed 20261126) and a cluster-bootstrap 95% interval for the drop in silent tasks
per 100 (10,000 resamples). Every comparison of the no-hook cell with the notes field, H1 and all hooks
has a permutation p at the floor of the test (about 5e-6), and every interval lies above 22 per 100. The
unclustered McNemar p is printed alongside.
