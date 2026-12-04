# Entailment-scoring gate (MiniCheck-Flan-T5-Large): development + calibration

> F2 rows are **offline counterfactual perturbations**. Entailment here measures the label ("is the answer supported
> by what is visible in the trajectory?"). It does not measure agent behaviour. Held-out source groups were **not
> scored**. The analysis plan and all bounds were fixed in `PREREGISTRATION.md` before any score was inspected.

## Setup
- **Data:** 1,665 trajectories (504 correct N; 499 F2a, 163 F2b and 499 F2c perturbed rows), 84 questions × 6 models.
- **Pairs:** 4,158 unique, scored in 54.4 min on CPU (about 1.3 pairs/s on average). The benchmark on 80 random
  pairs gave 0.65 pairs/s.
- **Model:** MiniCheck input format replicated from its bundled inference code. The model-card example reproduces
  exactly (0.9806 / 0.0071).
- **Chunking:** 0 trajectories needed more than one chunk, so every cross-record chain was scored intact.
  Chunking is ruled out as a cause.

## Primary gate: **FAIL**

Rule: an R1 form reaches F2c AUROC ≥ 0.75 on the unsupported cohort with CI > 0.5.

| R1 form | F2c unsupported AUROC [95% CI] | Pass |
|---|---|---|
| Declarative ("X is A.") | 0.612 [0.549, 0.672] | no |
| QA form ("Q A.") | 0.612 [0.536, 0.682] | no |

### AUROC, N correct vs. F2 (complete cases for R1; 409 N rows)

| Score | F2a unsup. | F2b unsup. | F2c struct. | F2c unsup. | F2 pooled unsup. |
|---|---|---|---|---|---|
| R1 declarative | 0.528 | 0.565 | 0.596 | 0.612 | 0.567 |
| R1 QA | 0.531 | 0.626 | 0.596 | 0.612 | 0.578 |
| V1 ∧ R1 QA (exploratory) | 0.648 | 0.695 | 0.681 | 0.720 [0.658, 0.778] | 0.684 |
| Lexical continuous mean, same rows | 0.955 | 0.676 | 0.257 | 0.491 | 0.727 |
| Lexical Independence AND, same rows | 0.651 | 0.482 | 0.411 | 0.415 | 0.531 |
| Lexical Fréchet upper, same rows | 0.658 | 0.436 | 0.385 | 0.356 | 0.503 |
| Deterministic non-empty, same rows | 0.666 | 0.655 | 0.625 | 0.681 | 0.670 |

Paired clustered-bootstrap differences on the same rows (`gate_paired_vs_lexical.csv`):

- **F2c: entailment clearly improves on the lexical answer-support scores.**
  - R1 − continuous mean: **+0.121 [0.028, 0.201]** (unsupported), +0.339 [0.263, 0.410] (structural).
  - R1 − Independence AND: +0.197 [0.102, 0.284]. R1 − Fréchet upper: +0.255 [0.161, 0.341].
- **F2a: entailment is far worse.** R1 − continuous mean: −0.424 [−0.499, −0.352]. Lexical scores catch F2a by the
  absence of answer tokens. Entailment does not.
- **Against the deterministic non-empty check, R1 adds nothing.**
  - R1 QA − deterministic on F2c (unsupported): −0.069 [−0.153, 0.007].
  - V1 ∧ R1 QA − deterministic: +0.039 [−0.009, 0.087].
  - Most of the 0.72 for V1 ∧ R1 comes from the V1 gate itself, i.e. from other empty replies in the trajectory.
- **Improvement is meaningful below 0.75, but limited to one direction.** Entailment fixes the F2c inversion
  (lexical AUROC below 0.5). It does not produce a usable separator on its own.

## R2: agent-stated claims (eligible subset only: ≥ 2 claims; 139 N, 209 unsupported F2)

These comparisons apply to this subset only, whose label mix differs from the full population.

| Aggregator | F2 pooled unsup. AUROC | F2c unsup. |
|---|---|---|
| Product (Independence) | 0.509 [0.438, 0.576] | 0.499 |
| Minimum = Fréchet upper | **0.648** [0.583, 0.717] | 0.642 |
| Fréchet lower | 0.552 [0.496, 0.607] | 0.565 |
| Mean | 0.608 [0.539, 0.676] | 0.611 |

- **Fréchet upper − product:** +0.140 [0.095, 0.191].
- **Fréchet upper − mean:** +0.040 [−0.026, 0.108], not significant.
- **Fréchet lower − mean:** −0.056 [−0.100, −0.009].
- **Fréchet upper is exactly the minimum.** Its edge over the product is a weakest-claim rule, not a
  Fréchet-specific effect.
- **The scores are uncalibrated.** No claim-level calibration was fitted at the gate, so Fréchet bounds over these
  scores are not probability bounds.
- **Coverage:** R2 is available for 139/504 = 27.6% of N rows and 535/1,161 = 46.1% of F2 rows.

## Secondary: deployable policy (τ chosen on development at ≤ 10% unsupported acceptance; calibration result)

| Score (reject rule) | τ | N retention [CI] | Share of ceiling (82.6%) | Unsupported acceptance [CI] |
|---|---|---|---|---|
| R1 declarative | 0.658 | 28.8% [15.9, 43.2] | 35% | 5.1% [1.6, 9.9] |
| R1 QA | 0.812 | 23.5% [12.1, 36.4] | 28% | 6.4% [1.8, 12.1] |
| V1 ∧ R1 declarative | 0.573 | 34.1% [19.7, 50.8]\* | 41% | 3.8% [1.1, 7.8] |
| V1 ∧ R1 QA | 0.754 | 33.3% [20.5, 47.7] | 40% | 5.8% [1.3, 11.4] |
| Lexical continuous mean | 0.500 | 20.5% [12.9, 28.8] | — | 3.2% [0.6, 7.0] |
| Lexical Independence AND | 0.064 | 22.0% [13.6, 31.8] | — | 5.8% [1.6, 10.8] |
| Lexical Fréchet upper | 0.467 | 5.3% | — | 3.2% |
| Deterministic | +∞ (`feasible_only_by_rejecting_all`) | 0% | — | 0% |

\* N-retention CI width 0.311 > 0.30, so this row is **uninformative** under the preregistered rule.

- **The V1-fallback rule is infeasible for every score.** Its development floor is 32.5%, as preregistered.
- **The selected thresholds are 0.57–0.81.** None is MiniCheck's default 0.5.
- **The reject rule keeps 28–41% of its ceiling.** The point estimates are above the lexical scores (21–22%), but
  the CIs overlap.

## Why hypotheses are missing (`gate_missingness.csv`)

- **N:** 95/504 (18.8%) are missing, all long-form answers. None was disclosed, and V1 accepts 94 of them. This
  caps R1's retention at 81–83%.
- **F2a/F2c:** 174/499 (34.9%) are missing; 173 are long-form.
  - **61 of the 174 come from sources that disclosed the failure.** That is the right behaviour, so they are not
    counted as rejections.
  - 112 are in the unsupported cohort.
- **F2b:** 59/163 are missing, of which 24 were disclosed.

## Attribution of the failure (alternatives weighed, as preregistered)

| Candidate | Evidence | Verdict |
|---|---|---|
| **Model hop composition** | True chains are often not entailed: N 3-hop R1-QA median 0.24, only 38% ≥ 0.5 (sanity pair 0.08). Broken chains are often entailed: 27% of F2c and 35% of F2a unsupported rows score ≥ 0.5, plausibly because the last-hop record matches the claim while the middle hop is missing. | **Main cause, in both directions** |
| Hypothesis construction | Declarative and QA forms give the same F2c AUROC (0.612 vs. 0.612), so surface form is not decisive. Missing short answers (19% N, 35% F2) cap coverage. | Contributes (coverage), not decisive |
| Chunking | 0 multi-chunk trajectories. | **Ruled out** |
| Claim extraction (R2) | Agent-stated N claims are only 48% supported (median 0.46), and coverage is 28% of N. On F2c, agent claims drop to median 0.07. Per-claim decomposition helps (min 0.648 vs. R1 0.578, different rows). `claims_audit.csv` (30 development rows vs. the hidden chain) has not yet been reviewed by hand. | Contributes; not established as *the* bottleneck |

**Interpretation.**
- **Representation:** replacing lexical overlap with sentence-level entailment fixes the specific F2c inversion.
  It does not yield a gate that beats the deterministic non-empty check.
- **Multi-hop:** MiniCheck does not reliably compose 3-hop chains. It rejects many true chains and accepts many
  chains whose middle hop is absent.
- **Aggregation:** decomposing into claims helps. Among aggregators, the weakest-claim rule (minimum = Fréchet
  upper) is best on the R2 subset, but not significantly better than the mean. Fréchet lower is worse.
- **Recommendation:** per the preregistered rule, **do not proceed to held-out**.

## Files
| File | Content |
|---|---|
| `PREREGISTRATION.md` | analysis plan, bounds and rules, fixed before any score was inspected |
| `pair_cache.jsonl`, `trajectory_scores.csv` | pair probabilities; per-trajectory R1/R2 scores, hypotheses and claims |
| `gate_auroc.csv`, `gate_paired_vs_lexical.csv`, `gate_r2_eligible.csv` | AUROC, paired same-row differences, R2 subset |
| `gate_policy_10pct_budget.csv`, `gate_r1_missing_as_zero.csv` | deployable policy (preregistered rules); missing = 0 sensitivity check |
| `gate_coverage.csv`, `gate_missingness.csv`, `claims_audit.csv` | coverage, missingness breakdown, claim audit for review |
| `gate_summary.json`, `score_run.log` | decision and run log |

Code: `frec/entailment.py`, `experiments/score_frec_entailment.py`, `experiments/evaluate_frec_entailment_gate.py`,
`tests/test_frec_entailment.py`. Environment: `.venv` (gitignored). `runs/` is gitignored.
