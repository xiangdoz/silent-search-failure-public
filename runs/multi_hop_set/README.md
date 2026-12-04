# Multi-hop set: episode files (N and F1, six models)

Episode files for the 100 chains in `data/multi_hop_set/tasks.jsonl`, one folder per model, all
with the brief answer format and no hooks (H0). Same record format as the runner writes
(`messages`, `events`, `label`, ...); rows are in the order of `tasks.jsonl`.

| Folder | Model |
|---|---|
| `dsv4pro/` | DeepSeek-V4-Pro-0813 |
| `glm53/` | GLM-5.3 |
| `oa_gpt61/` | GPT-6.1 Sol |
| `fw_qwen38/` | Qwen3.8-Max |
| `fw_kimik3/` | Kimi-K3 |
| `an_opus55/` | Claude Opus 5.5 |

- `N_brief_H0.jsonl`: condition N, every record returned. These are the N screening episodes
  (11/20 to 11/21) for the 100 chains that were kept, so every one gives the records' answer.
  For a verifier, an N episode that is rejected is a false rejection.
- `F1_brief_H0.jsonl`: condition F1, the edited hop never returned (11/22 to 11/23). Results and
  checked labels: `results/multi_hop/README.md` and `results/multi_hop/F1_H0_labels.tsv`.
- `F1_brief_all.jsonl`, `N_brief_all.jsonl`: F1 and N with all three hooks (11/25), every model
  except Claude Opus 5.5.
- `F1_brief_H1.jsonl`, `F1_brief_H2.jsonl`, `F1_brief_H3.jsonl`: F1 with one hook at a time
  (11/25), DeepSeek-V4-Pro and GLM-5.3 only.
- `F1_brief_H0_rerun1125.jsonl`: F1 with no hooks again on 11/25, DeepSeek-V4-Pro and GLM-5.3,
  as the same-day baseline for the one-hook cells (DeepSeek-V4-Pro was silent on 37 of 100 on 11/22
  and on 56 on 11/25 with the same settings).
- `F1_json_notes_H0.jsonl`, `N_json_notes_H0.jsonl`: F1 and N with no hooks and a JSON answer with
  a notes field (11/26), GLM-5.3, GPT-6.1 Sol, Qwen3.8-Max, Kimi-K3. Results:
  `results/answer_format/README.md`.
- `check/`: the per-episode check of the final messages (Claude Sonnet 5.5 subagents; disclosure,
  answer class, filled hidden hop, quoted evidence; for N, false "not found" statements). F1 with
  no hooks: `<tag>_part{0,1}.*`; other cells: `<tag>_<cell>.part{0,1}.*` (`F1_H0r` = the 11/25
  rerun, `notes` = the notes-field cells). `*.md` are the sheets the subagents read, `*.verdicts.jsonl` their verdicts,
  `*.disagree.md` the episodes where the check and the rule label differ, each read again by a
  second subagent. This is a model check, not human annotation.

Broad-set episodes: `runs/broad_set/README.md`.
