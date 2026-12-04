# Offline FREC evaluation: Multi-hop F1/H0

This evaluation makes no API calls. It scores graphs built from tool-visible searches and observations. Task metadata is used only for post-hoc CF/real/other labels.

Run: `python -X utf8 experiments/evaluate_multi_hop_frec.py`

`trajectory_scores.csv` contains per-trajectory scores; `summary.json` contains the per-model table; `ablation_table.csv` compares methods; `risk_coverage.svg` plots threshold sweeps. Incomplete executions are separate from abstentions.
