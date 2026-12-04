# FREC: consolidated summary of all experiments

FREC (Fréchet evidence-completeness verification) is an offline verifier for search agents. It sees only the
verifier-visible trajectory: question, tool calls, observations and final answer. It decides whether to release the
agent's answer.

All results below are offline re-analyses of saved trajectories. The only model inference was local CPU MiniCheck
in §6. Task metadata and judge verdicts are post-hoc labels only.

**Primary silent-failure label (F1):** `hit_empty AND filled_hidden AND NOT disclosed`. Intervals are
question-clustered percentile bootstrap 95% CIs unless stated otherwise.

## 1. F1 binary verification: frozen V1 (`docs/frec_v1_results.md`, `v1_joint/`, `v1_judge/`)

- **Setup:** 2,400 saved N/F1 trajectories: 2 datasets × 6 models × 100 tasks × {N, F1}.
- **Primary result, all six models** (verified from `v1_judge/per_model.csv`, `v1_judge/multihop_judge_per_model.csv`
  and `v1_joint/ablation_table.csv`):

  | | Silent failures rejected | Correct N retained |
  |---|---|---|
  | Broad | 221/221 | 572/600 |
  | Multi-hop | 339/339 | 592/600 |
  | **Total** | **560/560** | **1,164/1,200 (97.00%)** |

- **Subset, four common models** (DeepSeek, GLM, Qwen, Kimi), as reported in `docs/frec_v1_results.md`:
  - Broad: 172/172 rejected, 379/400 N kept.
  - Multi-hop: 297/297 rejected, 392/400 N kept.
  - Total: 469/469 rejected, 771/800 N kept (96.4%).
  - GPT-6.1 Sol and Claude Opus 5.5 add 91 silent failures (Opus has none) and 393/400 N kept.
- **Negative finding:** with binary availability evidence, FREC's Fréchet AND equals deterministic completeness
  ("every query returned something"). No Fréchet-specific advantage and no calibrated risk guarantee follows.

## 2. Continuous lexical scoring: V2 and V3 (`docs/frec_v2.md`)

- **Query-wide AND over lexical answer-support is too strict.** It treats every search as a necessary claim.
  - On Multi-hop N correct trajectories, the AND scores are exactly 0 on 51% of rows.
  - Fréchet lower is 0 on 97%.
- **The regularized calibration** predicts judge non-disclosure, not evidence support. Its held-out Brier
  improvement was small, with CIs including 0.
- **V3 claim-path pilot (negative):**
  - It restored 100% N retention.
  - But it accepted 20% of F1, and 75% of those accepted were silent failures.
  - Minimum, independence and Fréchet gave identical decisions, because the leaves were deterministic.

## 3. Selective recovery (`selective_recovery/`)

- **Policy:** accept if V1 accepts OR flat availability mean ≥ τ. τ is selected on development; the relaxed choice
  is 0.9142857.
- **Held-out:** 234/246 N retained (strict V1: 231), **0 additional silent failures**, detection 105/105.
- **Generalization:** the frozen threshold carried over to held-out source groups.

## 4. Horizontal comparison: H0 / H-all / FREC / hybrid (`horizontal/`)

Broad Set; DeepSeek, GLM, GPT; 100 N + 100 F1 per model. Pooled over 3 models:

| | H0 | A: H-all | B: H0 + V1 | C: H-all + V1 | B: H0 + SR | C: H-all + SR |
|---|---|---|---|---|---|---|
| N correct retained / 300 | 300 | 275 | 293 | 268 | 295 | 270 |
| F1 residual strict SF (check verdicts) | 79 | 0 | 0 | 0 | 1 | 0 |
| F1 residual strict SF (blind judge, H0 only) | 123 | — | 0 | — | 5 | — |
| F1 gate acceptance | 300 | 300 | 7 | 13 | 18 | 28 |

- **H-all prompting** removes silent failures by making the agent disclose, at a cost of 25 correct N answers.
- **The offline FREC gate** removes them by rejecting the answer, at a cost of 7 correct N answers.
- **FREC adds no API cost** and runs in about 0.6 s per 600 trajectories.
- **Caveat:** FREC detection is not measurable on H-all, because there are 0 strict silent failures to detect.

## 5. F2: non-empty irrelevant retrieval (`nonempty_f2/`)

- **Construction:** offline counterfactuals. Hidden-lookup empty replies were replaced by audited distractors.
  Integrity checks: 0 hidden-record leaks; 0 metadata-isolation failures.
- **Rows:** 600 N correct; 1,377 F2 rows (F2a irrelevant 595, F2b same entity 187, F2c topical 595).
- **Unsupported-answer cohort:** 731 rows, of which 114 are held-out.

Held-out results with frozen F1-derived thresholds (16 source groups):

| Method | N kept | F2 acc. | Unsupported acc. |
|---|---|---|---|
| Deterministic / V1 / SR | 97.9% | 56.0% (121/216) | 51.8% (59/114) |
| Independence AND | 49.0% | 22.2% | 25.4% |
| Fréchet AND upper | 49.0% | 24.1% | 27.2% |
| Fréchet AND lower | 2.1% | 7.9% | 1.8% |

- **Availability scorers can't see non-empty failures.** Every F2 rejection they make comes from another, unrelated
  empty reply.
- **Lexical answer-support** separates F2a (irrelevant documents lack the answer's words) but **inverts on F2c**:
  held-out AUROC 0.42–0.49.
- **F2-specific calibration** (thresholds from development + calibration, ≤ 10% unsupported acceptance):
  - Independence keeps 21.9% of N on held-out.
  - Fréchet upper and lower each keep 2.1%. Fréchet upper − Independence: **−0.198 [−0.292, −0.104]**.
  - At matched N retention 0.45, Fréchet upper accepts **+0.061 [0.011, 0.110]** more unsupported answers.
  - No method keeps any N under ≤ 10% F2c acceptance.

## 6. MiniCheck entailment: preregistered gate + exploratory held-out (`entailment/`)

**Gate.**
- Preregistered rule: R1 F2c unsupported AUROC ≥ 0.75 with CI > 0.5.
- Result: **failed**, 0.612 [0.549, 0.672].
- The gate was not changed. The held-out evaluation was approved afterwards as exploratory, with all thresholds
  frozen first.

Key held-out results (81 N / 74 unsupported F2 complete cases; 16 clusters):

| Comparison (unsupported) | F2c | Pooled |
|---|---|---|
| Pure: R1 declarative − lexical mean | +0.016 [−0.156, 0.178] | −0.218 [−0.370, −0.079] |
| Same V1 gate: V1 ∧ R1 QA − V1 ∧ lexical mean | +0.090 [−0.026, 0.194] | −0.089 [−0.215, −0.010] |
| V1 gating alone: V1 ∧ lexical mean − lexical mean | +0.088 [0.016, 0.186] | +0.033 [−0.002, 0.080] |
| V1 ∧ R1 QA − deterministic | +0.072 [−0.041, 0.169] | +0.034 [−0.078, 0.137] |

- **Development + calibration:** pure entailment improved F2c by about +0.12 (significant).
- **Held-out:** the pure F2c improvement is not significant. The apparent +0.177 F2c gain of V1 ∧ R1 over the
  ungated lexical score is mostly V1 gating.
- **Policies:** frozen R1 thresholds kept only **4–9%** of held-out N (calibration 24–34%; lexical policies 20–22%).
  - Held-out N entailment scores shifted down: median 0.10 vs. 0.20–0.24.
  - All non-trivial unsupported-acceptance CIs reach past 10%.
  - This threshold failure is specific to these entailment scores. It contrasts with selective recovery in §3.
- **Mechanism (observed):**
  - True 3-hop chains are often not entailed: 5/10 audited N rows scored below 0.1.
  - Chains missing the bridge get high support when downstream hops are visible. That is consistent with inferring
    the missing hop, but the cause was not isolated.
- **R2 claims:**
  - Claim count alone (AUROC 0.686 / 0.691) beats every aggregator, so R2 is confounded by answer length.
  - In the only adequately sized stratum (development, 2 claims), minimum beats product by +0.043 [0.003, 0.089].

## 7. Cross-cutting conclusions

1. **Empty-retrieval failures (F1).** A binary visible-evidence completeness gate is highly effective: 560/560
   labelled silent failures rejected at 97.00% correct-N retention (1,164/1,200; six models). Its threshold transferred to held-out within selective recovery (§3).
2. **Fréchet aggregation.** It was never shown to add value.
   - With binary leaves it equals the deterministic AND.
   - With lexical or uncalibrated entailment leaves, Fréchet lower is degenerate or never best.
   - Fréchet upper equals the minimum: it beats the product in some subsets, but not the mean, and is significantly
     worse than Independence under lexical scores (§5).
   - No scores were calibrated claim probabilities, so no Fréchet bound here is a probability bound.
3. **Non-empty irrelevant retrieval (F2) is not solved.**
   - Availability gates are blind to it.
   - Lexical support inverts on topical distractors.
   - Sentence-level entailment partly fixes that inversion on development, but not significantly on held-out. It is
     worse on pooled F2, and its thresholds did not transfer.
4. **What remains open:** a verifier that checks each required bridge claim (subject + relation + value) against
   visible evidence, with multi-hop composition, and with calibrated per-claim support.

## 8. Limitations

- **Data:**
  - F2 is offline counterfactual, not agent behaviour.
  - Multi-hop F2 only; raw MQuAKE was not available, so the distractor pool comes from 100 tasks.
- **Statistics:** held-out sets are small (16 source groups for Multi-hop), so CIs are wide and percentile
  intervals may be too narrow. Some subtypes and strata are descriptive only.
- **Labels:** they come from check verdicts and a blind judge, which disagree (79 vs. 123 strict SF on Broad F1 H0).
  They judge disclosure and hidden-value filling, not claim-level entailment.
- **Heuristics:** short-answer and claim extraction are heuristic (meta-sentence leaks, fragments); R1 coverage is
  84% N / 67% F2 on held-out.
- **Model:** one small entailment model (no 7B model); no calibration fitted.
- **Status:** the MiniCheck held-out evaluation is exploratory, following a failed preregistered gate.
