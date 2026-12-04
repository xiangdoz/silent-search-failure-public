# FREC V2 and V3 evaluation

This branch adds offline evidence-scoring experiments for saved search-agent trajectories. It does
not make model calls. Raw trajectories and generated reports stay in ignored `runs/` directories.

## Components

- `frec/continuous.py` computes bounded, lexical answer-support features from tool-visible
  documents. These are heuristic scores, not calibrated probabilities or entailment judgments.
- `frec/graph.py` propagates AND/OR scores with Fréchet lower/upper bounds and an explicitly
  optional independence aggregation. It includes a rounding guard for sharp floating-point bounds.
- `frec/v2_eval.py` provides source-question splits, trajectory features, post-hoc diagnostics,
  and a regularized calibration utility.
- `experiments/evaluate_frec_v2_actual.py` evaluates actual paired N/F1 trajectories from an
  external data root for Broad and Multi-hop sets.
- `frec/v3_claims.py` and `experiments/run_frec_v3_pilot.py` implement a bounded, development-only
  claim-path pilot.

## Reproduction

The actual trajectory evaluator expects a local data-root checkout containing `data/` and `runs/`.
It only reads that directory and writes results under this worktree's ignored `runs/` directory.

```powershell
python -X utf8 experiments/evaluate_frec_v2_actual.py --data-root <path-to-data-worktree>
python -X utf8 experiments/run_frec_v3_pilot.py --data-root <path-to-data-worktree>
python -m pytest -q
```

The V2 evaluator keeps source questions, variants, and all model trajectories together in
development/calibration/held-out splits. Matched-coverage thresholds use development only;
the logistic risk map uses calibration only; held-out rows are used only for evaluation.

## V2 findings

Actual N/F1 evaluation covered Broad and Multi-hop trajectories for six models. The available
independent checks judge final-message disclosure, hidden-value filling, and answer class. They do
not judge claim-by-claim evidence entailment.

The original query-wide AND representation is structurally too strict. It treats each search action
as a necessary claim and asks every query group to contain final-answer tokens. Intermediate records
often support earlier reasoning steps, and exploratory queries add zero-support leaves. This drove
continuous AND coverage near zero on normal-condition trajectories even when task records were
visible.

The regularized V2 calibration predicts judge-labeled non-disclosure, not semantic evidence support.
Its held-out Brier improvement over a calibration-prevalence baseline was small and its
source-cluster intervals included zero. It should not be presented as a statistical guarantee.

Fréchet and independence values over lexical heuristic scores are comparative ablations. They are
not probability bounds or estimates without calibrated marginals and defensible claim dependencies.

## V3 bounded pilot: negative result

V3 inspected 20 development Multi-hop source questions with paired N/F1 trajectories from six
models. It extracted compact title-reference paths from visible question, tool calls, observations,
and final answer, while discarding queries outside the path. It used no task metadata, hidden-link
location, reference chain, or judge label at inference time.

This restored normal-condition retention: 100% N correct-answer retention at the fixed pilot
cutoff, versus near-zero retention for V2's continuous query-wide AND. It did not safely solve F1:
20% of F1 trajectories were accepted, and 75% of those accepted F1 cases were independently
labeled silent. A model can pivot from a missing requested link to a complete visible alternate
chain, which the observed-path extractor cannot identify as unrelated to the requested
counterfactual.

V3 uses deterministic visible-evidence leaves because no defensible calibrated probability
estimator was available. Minimum, independence, and Fréchet aggregation then produced identical
release decisions. Mean aggregation accepted more F1 trajectories and increased residual silent
risk. The result does not justify a full-scale V3 evaluation without a stronger inference-time
representation of required claims.

## Tests

`tests/test_frec_graph.py` covers graph propagation and the rounding regression.
`tests/test_frec_real_eval.py` and `tests/test_frec_v2_eval.py` enforce visible-trajectory scoring
and source-split/calibration behavior. `tests/test_frec_v3_claims.py` checks metadata isolation,
exploratory-query exclusion, and missing-anchor handling.
