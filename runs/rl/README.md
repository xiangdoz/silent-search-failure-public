# RL episode files

One line per episode (`model`, `protocol`, `condition`, `track`, `id`, `question`,
`golden_answers`, `spans` = the full transcript, `n_search`, `end`). Code: `rl/`. Results and
label check: `results/rl/README.md`.

- `round2/`: `base`, `A3`, `B2`, `C2`, plain evaluation prompt, all conditions (N, E1, Einf, Rinf),
  both tracks. `paper_numbers.py` / `paper_numbers.json` and `table_v2_v2up_v2nf.txt`: the
  round-2 numbers.
- `round3/`: `<arm>__<protocol>.jsonl` with protocol `h1`, `h2`, `h3`, `all` (the hooks) or
  `contract` (the "answer unknown" sentence), for `base`, `A3`, `B2`, `C2`, `D2`, `D4`;
  `D2.jsonl` and `D4.jsonl` are those arms with their own training prompt. Summaries
  `R1_SUMMARY.md`, `R2_SUMMARY.md`, `R2b_D4_SUMMARY.md` (also in `results/rl/`).
