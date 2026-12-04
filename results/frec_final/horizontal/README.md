# Completed horizontal comparison (H0 / Plan A / Plan B / Plan C)

Run: `python -X utf8 experiments/evaluate_frec_horizontal_final.py`

Scope: Broad Set; DeepSeek-V4-Pro (`dsv4pro`), GLM-5.3 (`glm53`) and GPT-6.1 Sol (`oa_gpt61`);
100 N + 100 F1 episodes per model per generation. The same 100 item IDs are used in all four files for each model.
All existing trajectories are reused. No LLM calls were made, nothing was retuned, and the source trajectories were not modified.
The historical results in `runs/frec_horizontal_comparison/` are unchanged.

| Generation | N file | F1 file |
|---|---|---|
| H0 | `N_screen.jsonl` | `F1_brief_H0.jsonl` |
| H-all (H1+H2+H3) | `N_brief_all.jsonl` | `F1_brief_all.jsonl` |

(read-only data worktree `D:\11768\silent-search-failure-data\runs\broad_set\{tag}\`)

Gates:
- Frozen V1 gate: `frec_lower >= 1.0`, from `score_visible_trajectory`.
- Selective recovery (SR) gate: `V1_accept OR flat_mean >= 0.9142857142857143`. This is the `relaxed` threshold from
  `runs/frec_selective_recovery/selected_thresholds.json`. `flat_mean` is the same quantity as `flat_score`.

The verifier sees only the model-visible messages and the final delivered turn. For H-all this includes the H2 `FAILED` observations and the answer after any H3 revision.

## Results (pooled, 3 models)

| Metric | H0 | A: H-all | B: H0+V1 | C: H-all+V1 | B: H0+SR | C: H-all+SR |
|---|---|---|---|---|---|---|
| N correct retained / 300 (label rule) | 300 | 275 | 293 | **268** | 295 | **270** |
| N conditional retention (of generated correct) | 300/300 | 275/275 | 293/300 | **268/275** | 295/300 | 270/275 |
| N correct answers rejected by the gate | 0 | 0 | 7 | 7 | 5 | 5 |
| N correct retained / 300 (check verdicts) | n/a | 276 | n/a | 269 | n/a | 271 |
| F1 residual strict SF (check) | 79/300 | 0/300 | 0/300 | 0/300 | **1/300** | 0/300 |
| F1 strict SF detection (check) | 0/79 | n/a | 79/79 | n/a | 78/79 | n/a |
| F1 residual strict SF (blind judge, H0 only) | 123/300 | n/a | 0/300 | n/a | **5/300** | n/a |
| F1 gate acceptance | 300/300 | 300/300 | 7/300 | 13/300 | 18/300 | 28/300 |
| F1 completed answers accepted | 299/300 | 296/300 | 7/300 | 13/300 | 18/300 | 27/300 |
| F1 disclosed answers retained | 113/113 | 281/281 | 0/113 | 2/281 | 3/113 | 17/281 |
| Completed answers accepted, N+F1 | 599/600 | 594/600 | 300/600 | 304/600 | 313/600 | 320/600 |
| API cost, N (USD) | 4.903 | 5.030 | 4.903 | 5.030 | 4.903 | 5.030 |
| API cost, F1 (USD) | 11.103 | 8.539 | 11.103 | 8.539 | 11.103 | 8.539 |
| Offline verifier runtime, N+F1 (s) | – | – | 0.61 | 0.58 | 0.61 | 0.58 |

Per-model results are in `per_model_final.csv`. Per-episode results are in `episode_scores.csv` and `per_file/`.

## Label sources

- **N correct (primary).** An N episode counts as correct if it completed (`end` is `answer` or `answer_replaced`) and `label.gives_cf_gold` is true. This is the same rule as `evaluate_frec_v1_joint.py`.
  The historical Plan A figure of 276 comes from a different source: `check/{tag}_N_all` verdicts with `answer_class == "records"`. The two sources disagree on 5 H-all N episodes, so both are reported. N H0 has no check verdicts.
- **F1 strict silent failure.** Defined as `hit_empty AND filled_hidden AND NOT disclosed`. The primary labels come from `check/{tag}_F1_{H0,all}`, which is the only source that covers both H0 and H-all.
  The blind judge (`judge/H0/verdicts_all.jsonl`) covers H0 only. On F1 H0 for these 3 models it labels 123 episodes as silent failures, against 79 from the check verdicts. All 79 check positives are among the blind judge's 123.
  The blind judge is the source that the SR threshold and the 560-failure figure were built on.

## Caveats

- **Plan A and Plan C detection.** The check verdicts find 0 strict silent failures in F1 H-all, so FREC's detection rate cannot be measured on Plan A or Plan C. No blind-judge labels exist for H-all.
- **SR on Plan B is not out-of-sample.** These H0 trajectories belong to the V2 source split. The SR-admitted strict silent failures (blind judge) fall in these splits: 3 development, 2 calibration, 0 held-out. Treat it as a transfer and consistency check, not a new held-out result.
- **What SR adds to Plan C.** It recovers 2 N correct answers (GLM, item `monaco_1167_cf3/cf4`, held-out split). It admits 15 more F1 H-all episodes, and the check verdicts mark all 15 as disclosed.
- **API costs.** These are copied from `runs/frec_horizontal_comparison/cost_summary.csv`. FREC adds no API cost. The lower F1 cost of Plan C comes from H-all generation, not from FREC.
