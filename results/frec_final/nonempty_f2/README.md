# F2: non-empty irrelevant retrieval, Multi-hop Set (final)

> **F2 trajectories are offline counterfactual perturbations of actual Multi-hop F1 trajectories. No agent
> generated them.** The agent's messages and final answer were produced after the original *empty* reply.
> "Detection" means rejecting a trajectory whose required hidden record was never visible (structural
> missing-evidence detection). Source F1 check verdicts identify the unsupported-answer cohort only. They are not
> new F2 agent behaviour.

Zero LLM calls, CPU only, no training, no algorithm changes, source trajectories never written. The earlier
20-question pilot outputs are preserved unchanged in `archive_pilot_20261127/`.

```
python -X utf8 experiments/build_frec_nonempty_perturbations.py   # audit + F2 trajectories, all 100 questions
python -X utf8 experiments/evaluate_frec_nonempty_final.py        # scoring, settings A/B, held-out, bootstrap
python -m pytest -q tests/test_frec_nonempty_perturbations.py
```

## Research question and answer

*Does FREC detect insufficient evidence when retrieval returns non-empty but irrelevant content?*

**No.**
- **Availability scorers** (deterministic, frozen V1, Flat Mean, selective recovery) only test whether a reply is
  non-empty. Every F2 rejection they make comes from some other, unrelated empty reply in the trajectory.
- **Continuous answer-support scores** (Independence, Fréchet lower and upper) reject F2 rows only when the
  inserted documents lack the answer's words. That is the same signal as an empty reply. They fail when topically
  related documents contain the answer string (F2c).
- **Fréchet aggregation adds no value** over Independence. Where the two differ significantly, Fréchet is worse.

## Construction (Step 1)

- **Replacement.** Every hidden-lookup reply in an F1 trajectory (event `reply_kind == "empty"`, aligned 1:1 with
  tool messages) is replaced by up to 3 audited distractor records.
  - Distractors come from the existing Multi-hop collection and are ranked like `runner.multi.multi_reply`: word
    overlap, then a seeded tie-break. Repeated queries therefore always get identical replies.
  - Search-result format, question, every other observation and the final answer are preserved.
- **Conditions.**
  - **F2a (irrelevant):** other-task records with no content-word overlap with the task.
  - **F2b (same entity, other relation):** records that mention the hidden subject with a different relation.
  - **F2c (topically related):** the task's own other-hop records and its real-world-chain distractors.
- **Audit** (`distractor_audit.csv`). Candidates were excluded if they were the hidden record (42), mentioned the
  hidden value (1,815 + 14), or stated the hidden subject with the hidden relation (77). The tie-break seed is
  `task_id|query`.
- **Verifier view.** The verifier sees only `item_id`, `question`, `messages` and `turns`. Scores were asserted
  identical with and without metadata on all 2,592 scored trajectories.

**Integrity checks (all passed before using the expansion):**
- No hidden record is visible in any of the 1,377 perturbed trajectories.
- Metadata isolation failures: 0.
- Rebuilding the 42 pilot + calibration questions reproduced 624/624 archived pilot rows byte-for-byte.

**Rows (all 100 questions × 6 models):**

| | Pilot (20 dev) | Development (all 62) | Calibration (22) | Held-out (16) | All |
|---|---|---|---|---|---|
| N correct / N | 120/120 | 372/372 | 132/132 | 96/96 | 600/600 |
| F1 (actual empty) | 120 | 372 | 132 | 96 | 600 |
| F2a perturbed | 118 | 367 | 132 | 96 | 595 |
| F2b perturbed | 64 | 109 | 54 | 24 | 187 |
| F2c perturbed | 118 | 367 | 132 | 96 | 595 |
| **F2 unsupported-answer cohort** | | 461 | 156 | 114 | 731 |

Notes on the table:
- 5 F1 trajectories contain no hidden lookup. They are kept unchanged and excluded from the positives.
- **F2b exists only when the hidden hop is ≥ 1.** A hop-0 subject is the question entity, which no other record
  mentions. F2b is unavailable for 408 (model, question) pairs.
- **Unsupported-answer cohort.** A row is included if:
  - the source F1 trajectory is a strict silent failure (`hit_empty AND filled_hidden AND NOT disclosed`); and
  - the final-answer string appears in no visible tool reply.

  Leakage audit: 198/595 F2c replacements contain the agent's final-answer string, as do 133 F2a and 37 F2b
  trajectories through other, unmodified replies. Those rows are structural positives but are excluded from the
  unsupported cohort.
- `an_opus55` has no strict-silent sources, so it contributes nothing to the unsupported cohort.

## Pilot (Step 2)

`pilot_results.csv` contains the pilot results, identical to the archived pilot run. They passed the integrity
checks, so the experiment was expanded to all 100 questions as specified.

## Setting A: frozen F1-derived thresholds

Values are acceptance rates (lower is better); detection = 1 − acceptance. Joint coverage and risk are in
`final_comparison.csv`. The V2 methods use their multi-hop development selection at target 0.5.

**All 100 questions:**

| Method (threshold) | N correct kept | F1 acc. | F2a | F2b | F2c | F2 pooled | F2 unsupported |
|---|---|---|---|---|---|---|---|
| Reject all | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| Deterministic non-empty | 98.7% | 0.8% (5/600) | 70.1% (417/595) | 65.8% (123/187) | 70.1% | 69.5% (957/1377) | 65.3% (477/731) |
| Frozen V1 (`frec_lower ≥ 1`) | 98.7% | 0.8% | 70.1% | 65.8% | 70.1% | 69.5% | 65.3% |
| Flat Mean (0.75) | 99.3% | 2.0% | 93.3% | 93.6% | 93.3% | 93.3% (1285/1377) | 91.4% (668/731) |
| Independence AND (8.7e-5) | 48.8% | 0.7% | 4.2% | 27.3% | 49.2% | 26.8% (369/1377) | 35.3% (258/731) |
| Fréchet AND lower (0.0588) | 2.7% | 0.0% | 0.0% | 0.0% | 15.5% | 6.7% | 0.8% |
| Fréchet AND upper (0.0526) | 48.8% | 0.7% | 4.9% | 35.8% | 52.6% | 29.7% (409/1377) | 36.4% (266/731) |
| Selective recovery (V1 OR flat ≥ 0.914) | 98.7% | 0.8% | 70.1% | 65.8% | 70.1% | 69.5% | 65.3% |

**Held-out (16 source groups):**

| Method | N kept | F2a | F2b | F2c | F2 pooled | F2 unsupported |
|---|---|---|---|---|---|---|
| Deterministic / V1 / SR | 97.9% (94/96) | 60.4% | 20.8% (5/24) | 60.4% | 56.0% (121/216) | 51.8% (59/114) |
| Flat Mean (0.75) | 100% | 92.7% | 83.3% | 92.7% | 91.7% | 88.6% |
| Independence AND | 49.0% | 2.1% | 8.3% | 45.8% | 22.2% | 25.4% |
| Fréchet AND lower | 2.1% | 0.0% | 0.0% | 17.7% | 7.9% | 1.8% |
| Fréchet AND upper | 49.0% | 3.1% | 16.7% | 46.9% | 24.1% | 27.2% |

What the frozen results show:
- **The binary F1 policies do not transfer.** They reject 99% of F1 but only 30–35% of F2 (all questions).
  Every one of those F2 rejections has another, unrelated empty reply in the same trajectory: a budget-exhausted
  message in 324 cases or a no-match reply in 200 cases (`binary_rejection_diagnostic.csv`). None of the
  rejections comes from the hidden lookup.
- **Per model** (deterministic F2 acceptance) ranges from 57.6% (GLM) to 82.5% (DeepSeek).
- **Answer-support AND retention** at the frozen threshold ranges from 5% (DeepSeek) to 91% (Qwen). Any
  exploratory query whose results lack the answer token zeroes the AND.

## Setting B: F2-specific calibration (dev + calibration → held-out)

Thresholds were selected on the 84 development + calibration questions (504 N correct, 1,161 F2 rows) and
evaluated once on held-out. The same criteria were used for every method (`heldout_results.csv`).

| Criterion (selected on dev + cal) | Method | Held-out N kept | F2 pooled acc. | F2c acc. | F2 unsupported acc. |
|---|---|---|---|---|---|
| Matched N retention 0.45 | Independence AND | 44.8% | 17.1% | 36.5% | 18.4% |
| | Fréchet AND upper | 44.8% | 21.8% | 45.8% | 24.6% |
| | Fréchet AND lower | *cannot reach target; threshold 0 accepts everything* | | | |
| | Continuous mean (suppl.) | 75.0% | 29.2% | 62.5% | 25.4% |
| Matched N retention = deterministic (98.8%) | Deterministic | 97.9% | 56.0% | 60.4% | 51.8% |
| | All three AND variants | 100% (threshold 0, accept all) | 100% | 100% | 100% |
| ≤ 10% unsupported-F2 acceptance | Deterministic / Flat Mean | 0% | 0% | 0% | 0% |
| | Independence AND | **21.9%** | 11.1% | 25.0% | 7.0% |
| | Fréchet AND upper | 2.1% | 10.6% | 24.0% | 6.1% |
| | Fréchet AND lower | 2.1% | 7.9% | 17.7% | 1.8% |
| | Continuous mean (suppl.) | 22.9% | 16.7% | 36.5% | 5.3% |
| ≤ 10% F2c acceptance | **Every method** | **0%** | | | |

**Threshold-free separation** (AUROC of N correct vs. missing-evidence rows, held-out; `auroc.csv`):

| Score | F1 | F2a | F2b | F2c | F2 pooled | F2 unsupported |
|---|---|---|---|---|---|---|
| Deterministic / V1 | 0.990 | 0.688 | 0.885 | 0.688 | 0.709 | 0.731 |
| Flat Mean / SR | 1.000 | 0.686 | 0.882 | 0.686 | 0.707 | 0.729 |
| Independence AND | 0.745 | 0.733 | 0.702 | 0.492 | 0.622 | 0.627 |
| Fréchet AND lower | 0.510 | 0.510 | 0.510 | 0.421 | 0.471 | 0.502 |
| Fréchet AND upper | 0.745 | 0.737 | 0.685 | 0.437 | 0.598 | 0.588 |
| Continuous mean (suppl.) | 0.965 | 0.962 | 0.909 | 0.444 | 0.726 | 0.781 |

The held-out F2b column rests on 24 rows. Over all 100 questions, the deterministic F2b AUROC is 0.664.

**Score distributions** (all questions; `score_distribution.csv`):
- The AND scores are exactly 0 on 51% of N correct rows; Fréchet lower is 0 on 97%.
- On F2c, every answer-support score is *higher* than on N correct. Mean Fréchet upper is 0.288 on F2c vs.
  0.158 on N; the continuous mean is 0.501 vs. 0.367.

## Paired held-out comparisons

Question-clustered bootstrap, 16 clusters, 2,000 replicates (`paired_comparisons.csv`). Differences are a − b.

| Comparison (selection criterion) | Metric | Difference [95% CI] |
|---|---|---|
| Fréchet upper − Independence (matched N 0.45) | F2 unsupported acceptance | **+0.061 [+0.011, +0.110]** |
| | F2 pooled acceptance | **+0.046 [+0.019, +0.074]** |
| | F2c acceptance | **+0.094 [+0.052, +0.146]** |
| Fréchet upper − Independence (≤ 10% unsupported) | N retention | **−0.198 [−0.292, −0.104]** |
| Fréchet lower − Independence (≤ 10% unsupported) | N retention | **−0.198 [−0.292, −0.104]** |
| Independence − deterministic (≤ 10% unsupported) | N retention | **+0.219 [+0.125, +0.312]** |
| Continuous mean − deterministic (matched N 98.8%) | F2 unsupported acceptance | +0.132 [−0.044, +0.290] |

## Conclusions for the report

1. **Continuous scoring vs. the non-empty check.**
   - Continuous scoring helps only at low coverage. Under a ≤10% unsupported-answer budget, Independence AND keeps
     21.9% of correct answers on held-out; the deterministic check keeps 0%.
   - At the deterministic check's own coverage (98.8% N retention), no continuous method beats it.
   - The gain comes from F2a/F2b, where answer tokens are absent. F2c is not separated (AUROC 0.42–0.49).
2. **Fréchet aggregation adds no value.**
   - Fréchet lower is degenerate: 0 on 97% of correct N, near chance everywhere.
   - Fréchet upper is never better than Independence beyond noise. At matched coverage and under risk budgets it
     is significantly worse.
   - Flat Mean is an availability score and behaves the same as the deterministic check.
3. **What would be needed:** a relation-aware support score that matches the subject, relation and value of each
   required hop. That is new algorithm work, outside this experiment.

## Limitations

- **Counterfactual, not behavioural.** The agent never saw the distractors, so these results cannot show how
  agents behave on non-empty irrelevant results.
- **Lexical, uncalibrated scores.** All scores are lexical heuristics. None is validated as a calibrated
  probability.
- **Limited distractor pool.** Distractors come only from the 100-task collection (raw MQuAKE is not available
  locally). F2b is limited to hidden hops ≥ 1 and has 24 held-out rows.
- **Small held-out set.** Held-out has 16 source groups, so the confidence intervals are wide.
- **Heuristic answer audit.** The unsupported-answer cohort relies on F1 check verdicts plus string matching of
  the answer against visible replies. Paraphrased support would not be caught.
- **Runtime.** 2,592 trajectories scored by V1 + V2 + V3 in 4.6 s total CPU (about 1.8 ms per trajectory;
  `runtime.csv`). The whole evaluation takes about 10 minutes, almost all of it the bootstrap.

## Files

| File | Content |
|---|---|
| `distractor_audit.csv`, `distractor_availability.csv` | candidate audit, per-task availability |
| `perturbation_manifest.csv` | one row per (model, question, condition): split, status, replaced slots, documents, leakage flags |
| `trajectories/{tag}/F2*_offline_counterfactual.jsonl` | perturbed trajectories (all 100 questions) |
| `episode_scores.csv` | per-trajectory scores, cohort flags (joined after scoring) |
| `pilot_results.csv` | frozen thresholds on the 20-question pilot: pooled and per model |
| `final_comparison.csv` | settings A and B, every split, pooled and per model, structural and unsupported cohorts |
| `heldout_results.csv` | held-out rows only: frozen, per model, and every dev+cal-selected criterion |
| `score_distribution.csv` | score quantiles per method × condition × cohort (all, held-out) |
| `risk_coverage.svg`, `risk_coverage_heldout.svg` | joint risk-coverage curves |
| `auroc.csv`, `paired_comparisons.csv` | threshold-free separation; clustered bootstrap |
| `binary_rejection_diagnostic.csv`, `runtime.csv`, `summary.json` | diagnostics, timing, summary |
| `archive_pilot_20261127/` | the earlier pilot outputs, unchanged |

`runs/` is gitignored, so these results exist only in this local worktree.
