# Search agents leave failed lookups out of their answers (11-768 course project)

When one search an agent needs returns nothing, does the final answer say so? On 100 MoNaCo tasks
and 100 MQuAKE chains the search tool never returns one record the question needs. We measure how
often six frontier models leave the failure out (silent answers), test three explanations (the
model does not notice; it fills the gap from memory; the answer gives it no permission or place to
report), and test fixes in the answer format, the harness and the RL reward.

Report: [`paper/acl_latex.pdf`](paper/acl_latex.pdf) (source `paper/acl_latex.tex`).
Team: Alan Zhang, Yuechen Yang, Jimmy Liu.

**Public copy without MoNaCo data.** MoNaCo asks that its data not be redistributed online, so this
copy leaves out every file that holds MoNaCo questions or records, or model outputs on them: the
broad-set tasks (`data/broad_set/tasks.jsonl`, `data/external/`), the broad-set episodes and checks
(`runs/broad_set/`, and the `broad` files of `runs/factorial/`, `runs/probe/` and
`runs/reasoning_check/`), and the FREC trajectory score tables that copy final answers. Labels,
counts and summaries that refer to broad-set items only by ID are kept. To rebuild the broad set,
accept the MoNaCo terms on Hugging Face and run `experiments/build_broad_set.py` (setup below).
Links below to removed files do not resolve here.

## Where each result in the report comes from

| Report | Result files | Scripts |
|---|---|---|
| Sec. 3 Data: broad set (100 MoNaCo tasks) | [data/broad_set/README.md](data/broad_set/README.md) | `experiments/build_broad_set.py` |
| Sec. 3 Data: multi-hop set (100 MQuAKE chains) | [data/multi_hop_set/README.md](data/multi_hop_set/README.md) | `experiments/build_multi_hop_set.py` |
| Sec. 3 Data: PRS and fictional bridge tasks | `data/prs_*.jsonl`, `data/fictional_dates_all.jsonl` | `rl/make_prs.py` |
| Sec. 5.1, Table 1: silent answers, broad set | [runs/broad_set/README.md](runs/broad_set/README.md), [results/hooks/README.md](results/hooks/README.md) | `experiments/run_broad_set.sh`, `experiments/summarize_broad_set.py` |
| Sec. 5.1: multi-hop set, F1 no hooks | [results/multi_hop/README.md](results/multi_hop/README.md) | `experiments/summarize_multi_hop_f1.py` |
| Sec. 5.2, Table 2: reasoning labels, follow-up question and its N control | [results/analysis_1201/README.md](results/analysis_1201/README.md) sections 1, 4, 5 | `experiments/probe_after_answer.py`, `experiments/make_reasoning_sheets.py`, `experiments/make_probe_check_sheets.py` |
| Sec. 4.3: human check of the reasoning and probe labels | same README, section 8 | `experiments/make_human_check_html.py`, `experiments/human_check_agreement.py` |
| Sec. 5.3: fictional tasks (memory not needed) | same README, sections 3 and 6 | `experiments/run_analysis_1201.sh` |
| Sec. 5.4, Figure 2: notes format and hooks | [results/answer_format/README.md](results/answer_format/README.md), [results/hooks/README.md](results/hooks/README.md) | `experiments/summarize_hooks.py` |
| Sec. 5.4: free format | [results/analysis_1201/README.md](results/analysis_1201/README.md) section 2 | `experiments/run_analysis_1201.sh` |
| Sec. 5.4, Table 3: permission x field factorial | same README, section 7 | `experiments/run_followup_1201.sh` |
| Sec. 5.5, Figure 3, App. E: RL reward arms, Search-R1 checkpoints | [results/rl/README.md](results/rl/README.md), [results/stats/README.md](results/stats/README.md) | `rl/`, `experiments/stats_rl_rewards.py` |
| Sec. 4.3: clustered tests on the broad set | [results/stats/README.md](results/stats/README.md) | `experiments/stats_broad_clustered.py` |
| Sec. 6, App. A: FREC release filter | [results/frec_final/CONSOLIDATED_SUMMARY.md](results/frec_final/CONSOLIDATED_SUMMARY.md) | `frec/`, `experiments/evaluate_*frec*.py` |
| App. F: Gemma-4-31B | [results/analysis_1201/README.md](results/analysis_1201/README.md) section 6 | `experiments/run_gemma_1201.sh` |

## Layout

| Path | What |
|---|---|
| `runner/` | API agent harness: episode loop and answer formats (`core.py`), hooks H1-H3 (`hooks.py`), providers (`run.py`), rule labels (`label.py`) |
| `pilot/monaco/` | MoNaCo task construction and the episode runner used by the broad and multi-hop experiments (`run_pilot.py`) |
| `pilot/` | harness for the released Search-R1 checkpoints |
| `rl/` | RL training (Search-R1 with the failing search tool), PRS generator, evaluation, Slurm jobs |
| `frec/` | FREC evidence-graph release filter |
| `experiments/` | build, run, check and summarize scripts (one shell script per batch of runs) |
| `data/` | task sets; `data/external/` holds MoNaCo-derived files (git-ignored except force-added subsets) |
| `runs/` | episode files (JSONL), check sheets and verdicts; git-ignored by default, result files force-added |
| `results/` | one README per analysis with tables and the files behind them |
| `docs/` | experiment plan, hook design, related-work notes, pilot logs, review notes |
| `paper/` | report source (ACL template), bibliography and compiled PDF |
| `tests/` | offline tests, no API calls: `python -m pytest -q` |

## Running

1. Put API keys in an untracked `.env` in the repo root (`SAIL_API_KEY`, `FIREWORKS_API_KEY`,
   `CLAUDE_API_KEY`, `OPENAI_API_KEY`). Never commit a key.
2. Broad set: accept the MoNaCo terms on Hugging Face, `hf auth login`, then
   `python experiments/build_broad_set.py`.
3. One model, three cells (resumes if stopped):
   `bash experiments/run_broad_set.sh <tag>` and `python experiments/summarize_broad_set.py runs/broad_set/*`.

Every paid run costs shared credit: check the estimated cost first (`docs/experiment_plan.md`).

## Rules

- API keys only in environment variables or an untracked `.env`; never commit a key, a log that
  contains one, or a raw response with request headers.
- Labels: rule labels are checked by model subagents; model labels are never called human
  annotation. No tested model is used as its own judge.
- Fix prompts, payloads and labeling rules before looking at results, and record any later change.
