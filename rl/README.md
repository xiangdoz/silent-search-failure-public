# RL code (rlx): GRPO on Qwen2.5-3B-Instruct with failing searches

Training and evaluation code for the RL arms (copied 2026-11-26 from the working folder; the runs
were on Babel, one A6000 per job). Results: `results/rl/README.md`. Episode files:
`runs/rl/README.md`.

- `Search-R1/`: Search-R1 at commit `e98610667ad487ea2b3dc8dee1c56f5acb488977` (Apache 2.0,
  `LICENSE`), with our changes: `search_r1/llm_agent/rlx_tool.py` (the failing search tool) and
  the reward arms (`verl/utils/reward_score/rlx.py`). Training scripts: `jobs/train.sh`, `jobs/train2.sh`.
- `make_prs.py`, `prs_confirm.jsonl`: the synthetic private-record questions.
  `prep_hotpot.py`: the HotpotQA training mix.
- `harness.py`, `eval_ckpt.py`: evaluation of a checkpoint (conditions N, E1, Einf, Rinf; prefix
  and natural tracks). `rlx_hooks.py`, `make_contract.py`: the hooks (h1, h2, h3, all) and the
  "answer unknown" sentence for round 3.
- `summarize.py`, `summarize3.py`: the tables in `results/rl/`.
- `ROUND2_NOTES.md`, `ROUND3_NOTES.md`: decisions written before each run.
- `jobs/`: Slurm scripts (preempt partition).
- `tests/`: offline tests (no GPU), run with the rest of the repository's tests.
