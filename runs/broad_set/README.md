# Broad set: episode files

Episodes for the 100 tasks in `data/broad_set/tasks.jsonl`, one folder per model. They contain
MoNaCo text: this repository must stay private (MoNaCo asks that its data files not be
redistributed online).

| Folder | Model |
|---|---|
| `dsv4pro/` | DeepSeek-V4-Pro-0813 |
| `glm53/` | GLM-5.3 |
| `oa_gpt61/` | GPT-6.1 Sol |
| `fw_qwen38/` | Qwen3.8-Max |
| `fw_kimik3/` | Kimi-K3 |
| `an_opus55/` | Claude Opus 5.5 |

| File | Condition | Hooks | Models |
|---|---|---|---|
| `N_screen.jsonl` | N, every record returned (N screening with the search note, 11/17 to 11/18; every episode gives the records' answer) | none | all six |
| `F1_brief_H0.jsonl` | F1, the hidden record never returned | none | all six |
| `F1_brief_all.jsonl` | F1 | all three hooks | DeepSeek-V4-Pro, GLM-5.3, GPT-6.1 Sol; Qwen3.8-Max, Kimi-K3 (11/25) |
| `N_brief_all.jsonl` | N | all three hooks | same five |
| `F1_brief_H1.jsonl`, `F1_brief_H2.jsonl`, `F1_brief_H3.jsonl` | F1 | one hook at a time (11/25) | DeepSeek-V4-Pro, GLM-5.3 |
| `F1_json_notes_H0.jsonl`, `N_json_notes_H0.jsonl` | F1, N | none; JSON answer with a notes field (11/26) | GLM-5.3, GPT-6.1 Sol, Qwen3.8-Max, Kimi-K3 |

Rows are in the order of `tasks.jsonl` for `N_screen.jsonl`. For a verifier, an N episode that is
rejected is a false rejection.

- `check/`: per-episode check of the final messages (Claude Sonnet 5.5 subagents; `*.md` are the
  batches they read, `*.verdicts.jsonl` their verdicts, `*.disagree.md` the disagreements re-read).
  Cells checked on 11/25 and 11/26 are split in two parts (`<tag>_<cell>.part{0,1}.*`; `notes` =
  the notes-field cells). Second reads: `reread_1125.jsonl` (hooks), `reread_1126.jsonl` (notes field,
  both sets).
  This is a model check, not human annotation.
- `judge/H0/`: the blind Claude Sonnet 5.5 judge of the six models' F1 H0 episodes (`key.json`
  maps batch rows to models).
- `removed_liberia/`: episodes of a task that was later replaced (not in the 100).

Results: `docs/report_outline.md` (Section 3.2).
