# FREC controlled evidence-deletion pilot

This is an offline structural validation on 100 tracked MQuAKE-CF-3k tasks, **not** a real F1 agent evaluation. Each task's ordered records form an AND dependency graph for its final claim. The experiment evaluates the full graph and then deletes each hop in turn. `fail_index` and answer/gold fields are never passed to graph construction or used to choose a deletion.

The flat baseline accepts an evidence set when its mean deterministic leaf support is at least 0.75. This is a predeclared illustrative baseline, not a calibrated operating threshold. Frechet scores are dependence-robust intervals. The uncertainty examples use hand-specified synthetic marginals and make no learned/calibrated claim.

## Results

All 100 full chains were accepted by deterministic completeness, Flat Mean, and FREC. There are 315 single-hop deletion cases. FREC AND and deterministic completeness detect all 315. At threshold 0.75, Flat Mean detects 255/315: its 60 misses are the four-hop chains, where one missing hop still yields a mean of 0.75.

Flat Mean can match FREC on this binary deletion dataset only when the threshold is above 0.75 (0.80 through 1.00 in this sweep). This is a consequence of deterministic 0/1 leaves and does not establish calibrated or correlated-evidence performance.

| Threshold | Missing-hop detection | Full-chain acceptance | False rejection |
| ---: | ---: | ---: | ---: |
| 0.50 | 0.00% | 100.00% | 0.00% |
| 0.55 | 0.00% | 100.00% | 0.00% |
| 0.60 | 0.00% | 100.00% | 0.00% |
| 0.65 | 0.00% | 100.00% | 0.00% |
| 0.70 | 80.95% | 100.00% | 0.00% |
| 0.75 | 80.95% | 100.00% | 0.00% |
| 0.80 | 100.00% | 100.00% | 0.00% |
| 0.85 | 100.00% | 100.00% | 0.00% |
| 0.90 | 100.00% | 100.00% | 0.00% |
| 0.95 | 100.00% | 100.00% | 0.00% |
| 1.00 | 100.00% | 100.00% | 0.00% |

## Reproducibility

```powershell
python -m frec.experiment_deletion
python -m pytest -q
```

`frec.trajectory.extract_trajectory` is a read-only adapter for future F1 JSONL files. It extracts only search tool outputs visible to the model and the final delivered answer from `turns`; it excludes gold/task metadata.
