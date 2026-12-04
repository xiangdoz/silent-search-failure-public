# Entailment-based evidence scoring for non-empty retrieval failures: final report

**Status:**
- The preregistered gate **failed**: R1 F2c unsupported AUROC was 0.612 [0.549, 0.672], below 0.75. The gate
  decision, `PREREGISTRATION.md`, `gate_summary.json` and `README.md` are unchanged.
- The held-out evaluation below was approved afterwards as an **exploratory** follow-up. Its purpose is to measure
  improvement over the baselines, not to test an absolute threshold.
- All methods and thresholds were frozen in `frozen_heldout_config.json` before any held-out trajectory was scored.
- **The exploratory held-out F2c AUROC of 0.770 (V1 ∧ R1 QA) does not pass the gate.** That gate was defined for R1
  alone, on development + calibration, and it failed there. Most of that 0.770 comes from V1 gating, not from
  entailment (§3a).

**Scope:**
- F2 rows are **offline counterfactual perturbations** of Multi-hop F1 trajectories. Entailment measures whether the
  answer is supported by the visible evidence, not agent behaviour.
- Multi-hop Set only: F2 does not exist for the Broad Set.
- Model: MiniCheck-Flan-T5-Large (revision 96eafd0), CPU only, zero API calls.

## 1. Data and runtime

| | Development + calibration | Held-out |
|---|---|---|
| Source groups (questions) | 84 | 16 |
| Correct N / F2 perturbed / unsupported F2 | 504 / 1,161 / 617 | **96 / 216 / 114** (verified before scoring) |
| R1 hypothesis available, N / F2 | 81.2% / 64.9% | 84.4% (81/96) / 66.7% (144/216) |
| R2 eligible (≥ 2 claims), N / F2 | 27.6% / 46.1% | 28.1% (27/96) / 50.0% (108/216) |
| Trajectories needing more than one chunk | 0 | 0 |
| New pairs, MiniCheck time | 4,158 pairs, 54.4 min | 750 pairs, 9.3 min (9 reused from cache) |

Integrity checks:
- Held-out counts matched the frozen expectation.
- SHA-256 hashes of the frozen scoring code were verified at evaluation time.
- The verifier view is `item_id`, `question`, `messages`, `turns` only.
- The development/calibration cache was backed up before held-out scoring.
- 32 tests pass.

## 2. Development diagnostics (before held-out)

**Claims audit** (`claims_audit_reviewed.csv`, 30 rows reviewed by hand):
- R1 composition failures: 5/10 N rows had a *true* chain scored below 0.1; 2/20 F2 rows had a broken chain
  accepted.
- R2: 3 rows were fragments missing the bridge claim (scored 0.87–0.95), 3 had meta sentences leak through
  (all Opus), and 5 were single combined claims.
- In 4 rows the bridge claim scored low while the chain claim scored high, so the minimum rejected them correctly.

**High-scoring unsupported trajectories** (`dev_high_score_unsupported.csv`, top 15, scores 0.88–0.98):
- The bridge evidence is absent in every case, by construction.
- The visible records contain the *downstream* hops but not the bridge. Synthetic illustration, not taken from
  the dataset: for the question "official language of the country of the creator of X", the visible records state
  "X was created by P" and "the official language of country C is L", but no record links P to C.
- **Evidence substitution on the verifier side.** MiniCheck assigns high support even though the bridge is absent.
  That is consistent with it inferring the missing hop. It is not proof that it uses parametric (world) knowledge:
  the cause was not isolated.

**Claim count confound** (`claim_count_diagnostics.csv`):
- On the R2 eligible subset, claim count alone reaches AUROC **0.686**, above every R2 aggregator
  (minimum 0.648, mean 0.608, product 0.509).
- Within a single count stratum the aggregators do carry signal. With exactly 2 claims (70 N / 170 unsupported):
  minimum 0.772, product 0.729, mean 0.676, Fréchet lower 0.674.

**Paired policy comparison on calibration** (`paired_policy_comparison.csv`):
- V1 ∧ R1 kept 12–14 points more correct N than the lexical mean at equal unsupported acceptance:
  - V1 ∧ R1 QA − lexical mean: +0.129 [0.015, 0.258];
  - V1 ∧ R1 declarative − lexical mean: +0.136 [0.000, 0.303].
- Against lexical Independence, the difference was not significant: +0.114 to +0.121, with CIs crossing 0.

**R2 thresholds** (selected on development, checked on calibration, `dev_r2_threshold_selection.csv`):
- Unsupported acceptance already exceeded 10% on calibration for the product (14.7%), minimum (12.8%), mean (16.7%)
  and Fréchet lower (11.5%).

## 3. Held-out discrimination (AUROC, 16 clusters, 95% CI)

**Complete cases for R1** (81 N rows; 74 unsupported F2). Lexical scores are computed on the same rows.

| Score | F2a unsup. | F2b unsup. (10 rows) | F2c unsup. | F2 pooled unsup. | F2 pooled struct. |
|---|---|---|---|---|---|
| R1 declarative | 0.541 | 0.737 | 0.608 [0.448, 0.772] | 0.595 [0.421, 0.771] | 0.528 |
| R1 QA | 0.529 | 0.841 | 0.584 | 0.594 | 0.529 |
| V1 ∧ R1 declarative | 0.672 | 0.935 | 0.753 [0.589, 0.879] | 0.741 [0.566, 0.864] | 0.675 |
| V1 ∧ R1 QA | 0.691 | 0.942 | **0.770** [0.593, 0.896] | 0.758 [0.567, 0.884] | 0.677 |
| Lexical continuous mean | 0.986 | 0.930 | 0.592 | **0.814** [0.728, 0.888] | — |
| Lexical Independence AND | 0.704 | 0.644 | 0.488 | 0.605 | — |
| Lexical Fréchet upper | 0.704 | 0.637 | 0.414 | 0.573 | — |
| Lexical Fréchet lower | 0.512 | 0.512 | 0.497 | 0.506 | — |
| Deterministic = frozen V1 | 0.715 | 0.838 | 0.697 | 0.724 | — |

The lexical structural columns on these rows are in `heldout_auroc.csv`. On all 96 N / 216 F2 rows:
- lexical continuous mean, F2 pooled structural: 0.726;
- deterministic / V1: 0.709.

**Paired held-out differences on the same rows** (`heldout_paired_bootstrap.csv`):

| Comparison, unsupported cohort | F2c | F2 pooled |
|---|---|---|
| V1 ∧ R1 QA − lexical continuous mean | **+0.177 [0.033, 0.317]** | −0.056 [−0.191, 0.036] |
| V1 ∧ R1 QA − lexical Independence AND | **+0.282 [0.148, 0.392]** | +0.152 [−0.007, 0.268] |
| V1 ∧ R1 QA − lexical Fréchet upper | **+0.355 [0.245, 0.455]** | **+0.184 [0.047, 0.289]** |
| V1 ∧ R1 QA − deterministic non-empty | +0.072 [−0.041, 0.169] | +0.034 [−0.078, 0.137] |
| R1 declarative − lexical continuous mean | +0.016 [−0.156, 0.178] | **−0.218 [−0.370, −0.079]** |
| R1 declarative − deterministic | −0.089 [−0.263, 0.080] | −0.129 [−0.302, 0.061] |

Those V1 ∧ R1 rows compare a V1-gated score with an *ungated* lexical score, so they mix two effects. §3a separates
them.

### 3a. Pure entailment vs. V1 gating (identical R1 complete-case rows; `corrections_paired_auroc.csv`)

| Comparison (unsupported cohort) | Held-out F2c | Held-out pooled | Dev + cal F2c | Dev + cal pooled |
|---|---|---|---|---|
| **Pure entailment:** R1 declarative − lexical mean | +0.016 [−0.156, 0.178] | **−0.218** [−0.370, −0.079] | **+0.121** [0.033, 0.202] | **−0.160** [−0.223, −0.098] |
| **Pure entailment:** R1 QA − lexical mean | −0.008 [−0.177, 0.157] | **−0.219** [−0.366, −0.096] | **+0.121** [0.028, 0.201] | **−0.149** [−0.218, −0.083] |
| **Same V1 gate:** V1 ∧ R1 decl − V1 ∧ lexical mean | +0.073 [−0.039, 0.184] | **−0.106** [−0.224, −0.024] | **+0.118** [0.052, 0.184] | **−0.104** [−0.144, −0.062] |
| **Same V1 gate:** V1 ∧ R1 QA − V1 ∧ lexical mean | +0.090 [−0.026, 0.194] | **−0.089** [−0.215, −0.010] | **+0.122** [0.055, 0.187] | **−0.093** [−0.139, −0.049] |
| **V1 gating alone:** V1 ∧ lexical mean − lexical mean | **+0.088** [0.016, 0.186] | +0.033 [−0.002, 0.080] | **+0.107** [0.071, 0.146] | **+0.050** [0.031, 0.071] |

Reading the table:
- **Development + calibration.** Entailment improves F2c over the lexical mean by about +0.12, with or without the
  V1 gate.
- **Held-out.** That pure-entailment F2c improvement is **not significant**: +0.016 alone, +0.073 / +0.090 under
  the same V1 gate, and every CI includes 0. Applying V1 gating to the lexical mean adds a significant +0.088 by
  itself. Most of the held-out "V1 ∧ R1 vs. lexical" F2c gain (+0.177) is therefore attributable to V1 gating.
- **Pooled unsupported F2.** Entailment is significantly worse than the lexical mean in every comparison, gated or
  not.
- **Deterministic check.** Neither entailment form beats it.

## 4. Held-out end-to-end policies (frozen development thresholds; missing hypothesis = reject)

| Method | τ | Correct N kept [CI] | Unsupported acc. [CI] | Overall F2 acc. | Joint coverage (unsup.) | > 10%? |
|---|---|---|---|---|---|---|
| R1 declarative | 0.6584 | **4.2%** [1.0, 8.3] | 7.0% (8/114) [1.7, 16.1] | 11.6% | 5.7% | no; CI yes |
| R1 QA | 0.8117 | 7.3% [1.0, 14.6] | 9.6% (11/114) [3.1, 19.0] | 8.8% | 8.6% | no; CI yes |
| V1 ∧ R1 declarative | 0.5726 | 5.2% [2.1, 9.4] | 6.1% (7/114) [0.8, 15.7] | 9.3% | 5.7% | no; CI yes |
| V1 ∧ R1 QA | 0.7542 | 9.4% [1.0, 19.8] | 7.9% (9/114) [2.2, 17.8] | 8.8% | 8.6% | no; CI yes |
| Lexical continuous mean | 0.5000 | **19.8%** [13.5, 26.0] | 5.3% (6/114) [1.0, 11.1] | 16.7% | 11.9% | no; CI yes |
| Lexical Independence AND | 0.0638 | **21.9%** [12.5, 31.2] | 7.0% (8/114) [2.7, 12.5] | 11.1% | 13.8% | no; CI yes |
| Lexical Fréchet upper | 0.4667 | 2.1% | 5.3% | 10.2% | 3.8% | no; CI yes |
| Lexical Fréchet lower | 0.0588 | 2.1% | 1.8% | 7.9% | 1.9% | no |
| Deterministic (10%-budget τ = +∞) | +∞ | 0% | 0% | 0% | 0% | no |
| Frozen V1 (τ = 1) | 1.0 | 97.9% [94.8, 100] | **51.8%** (59/114) [35.7, 73.8] | 56.0% | 72.9% | **yes** |
| R2 product (eligible) | 0.0378 | 9.4% | **11.4%** (13/114) | 12.0% | 10.5% | **yes** |
| R2 minimum = Fréchet upper (eligible) | 0.0501 | 13.5% | **12.3%** (14/114) | 14.4% | 12.9% | **yes** |
| R2 Fréchet lower (eligible) | 0.0005 | 6.2% | 6.1% | 6.5% | 6.2% | no; CI yes |
| R2 mean (eligible) | 0.4806 | 14.6% | 9.6% | 13.9% | 11.9% | no; CI yes |

**Risk control is not guaranteed.**
- Every policy except deterministic and Fréchet lower has a held-out unsupported-acceptance CI that reaches past
  10%.
- The R2 product and minimum exceed 10% at the point estimate.
- Frozen V1 accepts 51.8% of unsupported answers.

**R1 thresholds do not carry over to held-out.**
- Correct-N retention fell from 23.5–34.1% on calibration to 4.2–9.4% on held-out.
- Held-out correct-N entailment scores are much lower: median R1 declarative 0.101 vs. 0.201 (development) and
  0.242 (calibration).
- Only 5% (declarative) and 9% (QA) of held-out N rows clear the frozen thresholds, vs. about 30% on development.
- The lexical thresholds carried over (19.8–21.9%).

**Paired held-out policy differences** at nearly equal unsupported acceptance (differences −0.009 to +0.044, all
CIs include 0): entailment keeps **fewer** correct answers than the lexical policies.
- V1 ∧ R1 QA − lexical mean: −0.104 [−0.188, −0.021].
- V1 ∧ R1 QA − Independence AND: −0.125 [−0.219, −0.031].
- R1 declarative − Independence AND: −0.177 [−0.271, −0.083].

**This reverses the calibration result** (+0.129 for V1 ∧ R1 QA − lexical mean).

**Scope of the threshold failure.**
- This is a failure of the frozen MiniCheck R1 thresholds to carry over across source groups. Its likely cause is
  the downward shift in held-out N entailment scores, i.e. sensitivity to which questions are in the split.
- It is **not** evidence that selective recovery in general fails to generalize. The earlier selective-recovery
  policy (`runs/frec_selective_recovery/`) used a binary V1 gate plus a flat availability score. Its frozen
  development threshold kept 234/246 held-out N answers, with 0 additional silent failures and detection 105/105.

## 5. R2 aggregators on identical eligible held-out rows (27 N / 43 unsupported F2)

| Score | F2 pooled unsup. AUROC [CI] | F2c unsup. (16 rows) |
|---|---|---|
| Product (Independence) | 0.485 [0.361, 0.608] | 0.440 |
| Minimum = Fréchet upper | 0.612 [0.503, 0.736] | 0.574 |
| Fréchet lower | 0.533 [0.445, 0.621] | 0.551 |
| Mean | 0.622 [0.492, 0.752] | 0.581 |
| Claim count alone | 0.691 [0.623, 0.775] | 0.696 |
| Lexical continuous mean (same rows) | **0.832** [0.718, 0.910] | 0.654 |
| Lexical Independence AND (same rows) | 0.710 | 0.613 |
| Deterministic (same rows) | 0.756 | 0.719 |

Paired differences:
- Fréchet upper − product: +0.127 [0.012, 0.293].
- Fréchet upper − mean: −0.010 [−0.138, 0.174].
- Fréchet lower − mean: −0.089 [−0.202, 0.032].
- Product − mean: −0.137 [−0.228, −0.067].
- Entailment product − lexical Independence: −0.225 [−0.383, −0.041].
- Entailment mean − lexical mean: −0.211 [−0.347, −0.043].

### 5a. Claim-count confound (`claim_count_diagnostics.csv`, `claim_count_strata.csv`)

**Claim count alone is a confound.** It reaches AUROC 0.686 (development + calibration) and 0.691 (held-out), above
every R2 aggregator. Correct-N rows tend to have more agent-stated claims. So R2 AUROCs on the eligible subset partly
measure how verbose the agent was, not how well its evidence supports it.

Within-stratum AUROC, F2 pooled, unsupported cohort:

| Split | Stratum | N / unsupported / clusters | Product | Minimum | Mean | Fréchet lower | Minimum − product (paired) |
|---|---|---|---|---|---|---|---|
| Dev + cal | 2 claims | 70 / 170 / 70 | 0.729 | 0.772 | 0.676 | 0.674 | **+0.043 [0.003, 0.089]** |
| Dev + cal | 3 claims | 12 / 27 / 22 | 0.778 | 0.735 | 0.716 | 0.519 | not computed (sparse) |
| Dev + cal | ≥ 4 claims | 57 / 12 / 57 | 0.635 | 0.620 | 0.827 | 0.518 | not computed (sparse) |
| Held-out | 2 claims | 13 / 34 / 14 | 0.672 | 0.756 | 0.670 | 0.631 | not computed (sparse) |
| Held-out | 3 claims | 3 / 7 / 6 | 0.714 | 0.429 | 0.714 | 0.571 | not computed (sparse) |
| Held-out | ≥ 4 claims | 11 / 2 / 11 | 0.545 | 0.455 | 0.727 | 0.500 | not computed (sparse) |

- A paired difference was computed only where each group had ≥ 15 rows and there were ≥ 8 clusters.
- **Where it could be computed** (development 2-claim stratum), minimum beats product by a small but significant
  +0.043.
- **Elsewhere, no conclusion is drawn.** Strata with 2–13 rows in a group, including every held-out stratum, are
  descriptive only. The aggregator ranking changes across those strata, e.g. mean is best with ≥ 4 claims on
  development.

These entailment scores are **uncalibrated**. They are not calibrated claim-support probabilities, so Fréchet
bounds over them are not probability bounds. "Fréchet upper" is exactly the minimum: its edge over the product is a
weakest-claim effect, not evidence for Fréchet aggregation. No aggregator beats claim count alone on this subset.

## 6. Report-ready conclusions (corrected)

1. **The preregistered gate failed** (R1 F2c unsupported AUROC 0.612 < 0.75) and stays failed. Everything on
   held-out is exploratory. The held-out 0.770 for V1 ∧ R1 QA is not a gate pass.
2. **Pure entailment improvement is limited to F2c, and does not replicate on held-out.**
   - On development + calibration, MiniCheck improves F2c over the lexical continuous mean by about +0.12, with or
     without the V1 gate.
   - On held-out the pure effect is not significant: +0.016 [−0.156, 0.178] alone; +0.073 to +0.090 under the same
     V1 gate, CIs including 0.
   - The large held-out "V1 ∧ R1 vs. lexical" F2c gain (+0.177) is mostly V1 gating. V1 gating applied to the
     lexical score alone adds +0.088 [0.016, 0.186].
3. **On pooled unsupported F2, entailment is significantly worse than the lexical mean.** Held-out: −0.218 alone,
   −0.089 to −0.106 under the same V1 gate. It never beats the deterministic non-empty check.
4. **The frozen MiniCheck thresholds do not carry over across source groups.**
   - Held-out N retention fell to 4–9%, vs. 24–34% on calibration and 20–22% for the lexical policies.
   - Every held-out unsupported-acceptance CI except the trivially conservative policies reaches past 10%.
   - This result is specific to these entailment thresholds. The earlier binary selective-recovery policy
     transferred to held-out (234/246 N kept, 0 additional silent failures).
5. **Mechanism (observed, not proven).**
   - MiniCheck often fails to compose true multi-hop chains: 5/10 audited N rows were scored below 0.1.
   - It gives high support to chains whose bridge record is absent when downstream hops are visible. That is
     consistent with it inferring the missing hop, but the cause was not isolated.
6. **Aggregation.**
   - Claim count alone (AUROC 0.686 / 0.691) beats every R2 aggregator, so R2 results are confounded by answer
     verbosity.
   - Within the only adequately sized stratum (development, 2 claims), minimum beats product by +0.043
     [0.003, 0.089]. Other strata are sparse and their ranking is inconsistent.
   - "Fréchet upper" equals the minimum. The scores are uncalibrated, so Fréchet bounds are not probability bounds.
     **No evidence supports a Fréchet-specific advantage.**

## 7. Limitations
- **Data:** offline counterfactual F2; Multi-hop Set only; 16 held-out clusters (wide CIs, percentile bootstrap
  likely too narrow); F2b held-out has 10–24 rows (descriptive only).
- **Coverage:** an R1 hypothesis is missing for 16% of N and 33% of F2 rows (rejected by rule); R2 covers 28% of N.
- **Method choices:**
  - One small model (no 7B model, by constraint).
  - Heuristic short-answer and claim extraction (meta sentences leak; fragments omit the bridge).
  - No calibration fitted.
- **Status of the evaluation:**
  - The held-out evaluation was approved after the gate failed, so it is exploratory.
  - The development diagnostics were inspected before freezing. Thresholds were not changed by them.

## Files
- **Frozen config:** `frozen_heldout_config.json`.
- **Final corrections (cached scores only):** `corrections_paired_auroc.csv`, `claim_count_strata.csv`;
  code `experiments/evaluate_frec_entailment_corrections.py`.
- **Development diagnostics:** `claims_audit_reviewed.csv`, `claim_count_diagnostics.csv`,
  `paired_policy_comparison.csv`, `dev_r2_threshold_selection.csv`, `dev_r2_lexical_vs_entailment.csv`,
  `dev_high_score_unsupported.csv`.
- **Held-out:** `heldout_trajectory_scores.csv`, `heldout_auroc.csv`, `heldout_policy_results.csv`,
  `heldout_r2_comparison.csv`, `heldout_paired_bootstrap.csv`, `heldout_risk_coverage.svg`,
  `heldout_summary.json`, `heldout_score_run.log`.
- **Gate (unchanged):** `PREREGISTRATION.md`, `README.md`, `gate_*.csv`, `gate_summary.json`.
- **Caches:** `pair_cache.jsonl` (4,908 pairs) and `pair_cache_devcal_backup.jsonl`.
- **Code:** `frec/entailment.py`, `experiments/score_frec_entailment.py` (added `--heldout-only`),
  `experiments/evaluate_frec_entailment_gate.py` (loader now takes a path; gate outputs unchanged),
  `experiments/evaluate_frec_entailment_heldout.py`, `experiments/review_frec_claims_audit.py`.
- **Not committed:** `runs/` is gitignored and nothing is committed.
