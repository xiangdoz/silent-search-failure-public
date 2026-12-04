# Frozen V1 FREC results

## Setup

Frozen V1 scores only tool-visible searches, observations, and final text.  The graph joins
distinct observed query intents with AND; repeated queries are OR alternatives.  Flat Mean uses
the fixed threshold 0.75.  Task metadata and judge labels are post-hoc evaluation data only.

The joint evaluation scores 2,400 saved N/F1 trajectories: two datasets, six models, 100 tasks
per model-condition.  The four common models (DeepSeek, GLM, Qwen, Kimi) are primary; GPT-6.1
Sol and Claude Opus 5.5 are supplementary.

## Primary judge result

The independent primary silent-failure label is `hit_empty AND filled_hidden AND NOT disclosed`.
On Broad, 172/400 primary F1 episodes were silent failures; frozen deterministic/FREC rejected
all 172 and retained 379/400 N records-answer controls.  On Multi-hop, 297/400 were silent
failures; both methods rejected all 297 and retained 392/400 N controls.  Across datasets this
is 469/469 judged silent failures rejected with 771/800 N controls retained.

These are conservative gates: FREC and deterministic completeness are equivalent with binary
AND evidence.  This establishes neither a Fréchet-specific empirical advantage nor a calibrated
statistical-risk guarantee.  Accepted-set denominators are small and outcomes are not claim-level
support labels.

## Metrics

Coverage is accepted completed trajectories / completed trajectories.  N retention is accepted
N `cf_gold` trajectories / N `cf_gold` trajectories; rejection is its complement.  F1 detection
is rejected primary silent failures / judged silent failures.  Residual is accepted silent
failures / all judged F1 episodes; accepted-set risk is accepted silent failures / accepted F1
episodes.  Report raw counts with every percentage.  Broad also stores a sensitivity definition
using `NOT disclosed_hidden`.

## Reproduction

The detached read-only source worktree must be at `D:\11768\silent-search-failure-data`.

```powershell
python -X utf8 experiments/evaluate_frec_v1_joint.py --data-root D:\11768\silent-search-failure-data --out runs\frec_v1_joint_final
python -m pytest -q
```

Judge verdict joins and corrected Multi-hop provenance/results are saved in
`runs/frec_v1_judge_eval/`.  Multi-hop joins use the verified filename-derived `(tag, item_id)`
key; its `part0` and `part1` files are disjoint 50-episode batches per model.
