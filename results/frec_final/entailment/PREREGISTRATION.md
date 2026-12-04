# Entailment gate: preregistered analysis (written 2026-11-27, before any gate score was inspected)

At the time of writing, MiniCheck scoring was about 17% complete (704/4,158 pairs). No `trajectory_scores.csv`
existed, and no AUROC had been computed.

## Data
- Gate splits only: pilot_development + development + calibration (84 questions × 6 models).
- Held-out source groups are not scored until the gate results are approved.
- Positives:
  - **structural cohort:** every perturbed F2a/F2b/F2c row;
  - **unsupported cohort:** strict-silent source, and the answer string is absent from every visible reply.
- Negatives: N correct (504).

## Primary (unchanged from the approved plan)
- **Metric:** threshold-free AUROC of N correct vs. F2, per subtype and pooled, for each cohort. CIs come from a
  question-clustered bootstrap (2,000 replicates, seed 11768).
- **R1 rows:** complete cases only, i.e. rows where a visible short answer exists. This subset is known to be
  label-skewed: a hypothesis is missing for 19% of N rows vs. about 35% of F2a/F2c rows.
- **Pass rule:** an R1 form (declarative or QA) reaches F2c AUROC ≥ 0.75 on the unsupported cohort, with the 95%
  CI lower bound > 0.5. Meeting it is required to proceed to the full and held-out evaluation.
- **Paired lexical baselines** use exactly the same rows as each entailment metric:
  - R1: complete cases.
  - R2: the eligible subset (≥ 2 agent-stated claims). Comparisons on this subset are not extended to the full
    population.

## Secondary: deployable policy on the full row set (missing-hypothesis rule fixed now)
- **Policy:** accept a trajectory iff its score ≥ τ.
- **Missing rules,** both fixed in advance and both reported:
  1. **reject:** a missing hypothesis means reject.
  2. **fallback_v1:** a missing hypothesis means accept iff frozen V1 accepts (`frec_lower ≥ 1`).
- **Threshold selection:** τ is selected on development only (pilot_development + development), using the
  criterion "maximise N retention subject to pooled unsupported-F2 acceptance ≤ 10%". The candidate grid is the
  observed scores, so MiniCheck's default 0.5 is never assumed. Lexical baselines are selected the same way.
- **Evaluation:** once, on the calibration split (22 questions), with all rows included. Reported: N retention,
  pooled and per-subtype unsupported acceptance, and structural acceptance.

### Score-independent bounds (computed before any MiniCheck score was inspected)
These bounds follow from hypothesis availability, cohort membership and V1 alone. They hold for every τ and
every scorer, so reaching them is not a scorer failure.

| Bound | Development | Calibration |
|---|---|---|
| **reject:** maximum possible N retention (correct N rows with a hypothesis) | 300/372 = **80.6%** | 109/132 = **82.6%** |
| **fallback_v1:** minimum possible pooled unsupported acceptance (rows with no hypothesis that V1 accepts) | 150/461 = **32.5%** | 36/156 = **23.1%** |
| fallback_v1 floor, F2a / F2b / F2c | 32.2% / 25.4% / 35.3% | 25.0% / 14.3% / 25.0% |

- **fallback_v1 is infeasible under the 10% budget by construction** (its development floor is 32.5%). The script
  reports it as `infeasible` together with its floor. No τ is substituted.
- Under the reject rule, τ = +∞ (reject every scored row) is always feasible with 0 retention. If that is the
  selected τ, it is flagged `feasible_only_by_rejecting_all`.
- Calibration acceptance is judged by its question-clustered 95% CI (22 clusters), not by "≤ 10% exactly". τ sits
  at the edge of the budget on development, so calibration acceptance somewhat above 10% is expected.

### Minimum-information rule (fixed before results)
- **Count threshold.** A subtype result on a split is **descriptive only** (neither pass nor fail) if it rests on
  fewer than **15 contributing question clusters** or fewer than **40 rows**.
  - Unsupported-cohort counts: development F2a 208 rows / 62 clusters, F2b 63 / 19, F2c 190 / 62. Calibration F2a
    64 / 22, **F2b 28 / 9**, F2c 64 / 22.
  - So **calibration F2b is descriptive only.**
- **Width threshold.** Any calibration policy interval whose 95% CI is wider than **0.30** is reported as
  **uninformative**, whatever its point estimate. Percentile bootstrap intervals with 22 clusters are likely
  too narrow, so even intervals that meet this threshold are read conservatively.
- **The primary AUROC gate is not affected.** It uses development + calibration pooled: F2c unsupported is
  254 rows / 84 clusters.
- **The policy-level question is fixed:** under the reject rule (the only feasible rule), how much of the 80.6%
  (development) / 82.6% (calibration) N-retention ceiling is kept at ≤ 10% unsupported acceptance?

### Expected pattern, recorded in advance
- F2 exists only for the Multi-hop Set, where MiniCheck's hop composition is weakest (sanity pair: 0.08). R1
  failing while R2 passes on its subset would therefore be consistent, not contradictory.
- An R2 pass supports the evidence-representation hypothesis. Because R2 is available for only 28% of N rows, it
  does not by itself make a deployable gate.

## Missingness breakdown (descriptive)
For each condition, rows lacking an R1 hypothesis are broken down by:
- short-answer source (explanation only, empty);
- source disclosure (`source_disclosed`);
- answer form (long-form, defined as more than 8 words).

Disclosed rows are reported as a separate category, not as rejections.

## Not done at the gate
- **No calibration fitting.** Claim-level calibration (needed before any Fréchet use) and trajectory-level
  calibration are kept distinct in the later full evaluation. Calibrated trajectory scores are never treated as
  per-claim probabilities.
- **No Broad Set analysis.** F2 trajectories exist only for the Multi-hop Set, so R1 cannot be reported per
  dataset without building Broad F2. That is out of scope for this gate and is noted as a limitation.
- **Failure attribution.** If the gate fails, these explanations are weighed: claim extraction, MiniCheck's
  multi-hop composition (a 3-hop declarative true chain scored 0.08 in the sanity check), hypothesis
  construction, and chunking. No single cause is asserted.
