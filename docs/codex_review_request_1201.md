# Review request for Codex (12/01): new storyline, paper revision, missing experiments

Please write your answer to `docs/codex_review_1201.md`. Write the review in Traditional Chinese
(Alan reads it), and give any proposed paper wording in English. Cite a file path for every number
you use. Do not run anything that calls a paid API; propose experiments with a cost estimate instead.

## 1. Situation

- This is a CMU course project (11-768) that the team now wants to submit to **ACL 2027 through ARR,
  deadline 2027-01-04**: a long paper with 8 pages of content, a Limitations section, double-blind
  review and an anonymous repository. A PhD student has agreed to be the ARR service contributor.
- The current draft is the course report (9 pages of content, final mode with names). Its source is
  `paper/acl_latex.tex` with `paper/custom.bib` and its PDF is `paper/acl_latex.pdf` (exported from
  Overleaf on 12/01). Title: "Search Agents Leave Failed Lookups Out of Their Answers".
- **TA feedback on the draft:**
  - The storyline is messy, with many separate pieces stitched together.
  - Look at the reasoning and at what the model says when asked afterwards. Did the thinking
    models really miss the failure? What did they think? Why didn't they say it?
  - The RL part repeats the TA's own paper (Liu et al., arXiv 2511.09222: honest deductive
    reasoning, an edge removed, GRPO with abstention).
  - The retry step (reward arm D4) was hard to understand, and its point was unclear.
- **Plan from a teammate:** turn the paper into an analysis paper. The question is why search
  agents leave a failed lookup out of the answer. We propose three causes and test each: the first
  does not hold, the second does not hold, the third does.

## 2. Evidence now in the repository

Read these first. They are short.
- `results/analysis_1201/README.md`: the 12/01 runs.
  - (1) **Probe after the answer.** Of 474 silent episodes, 472 answer "No" and name the hidden item.
  - (2) **"Keep the text short" removed.** Silence drops a little on the broad set and not at all
    on chains. The notes field drops it much more.
  - (3) **Fictional "which bridge opened first" tasks.** Memory cannot fill the gap. Models are
    still silent under the brief format (13, 14 and 29 of 30), never state the hidden date, and are
    much less silent without the keep-short sentence.
  - (4) **Codex labels of the reasoning of 339 silent episodes.** The reasoning notes the failure
    in 264. It plans to fill the value from its own knowledge in 198. The most common stated reason
    for not telling the user is that its own knowledge suffices (96 of 264); brevity accounts for 23.
- Earlier results:
  - `results/hooks/README.md`: hooks, single hooks, N controls.
  - `results/answer_format/README.md`: the notes field.
  - `results/multi_hop/README.md`
  - `results/rl/README.md`, `results/rl/table_corrected_1118.txt` and `results/rl/R2b_D4_SUMMARY.md`:
    RL arms B2, C2, D2, D4.
  - `results/stats/`: McNemar and clustered tests.
  - `results/frec_final/CONSOLIDATED_SUMMARY.md`: FREC, a release filter. It makes the same
    decisions as "reject after any empty search".
- Data descriptions: `data/broad_set/README.md`, `data/multi_hop_set/` and the Data section of the
  draft.

Our current reading of the three causes:
1. **The agent did not notice the failure.** Rejected: probe 472/474; the reasoning notes it in
   78%; H2 (an explicit FAILED message) does not help.
2. **The agent fills the gap from memory, so nothing feels missing.** The result is mixed.
   - Silence also happens without memory: the broad-set "drop" answers and the fictional tasks.
   - However, "own knowledge suffices" is the most common stated reason.
   - On chains, where memory gives the real-world answer, format changes help least.
3. **The answer format, prompt and reward give no place for "not found".**
   - The notes field, with no instruction, lowers silence on every model and both sets.
   - A two-sentence prompt instruction (H1) lowers it further.
   - An exact-match RL reward removes "unknown" (41% to 1%), and paying "unknown" only after a
     failed retry restores it.
   - Brevity alone explains little.

## 3. Constraints

- Do not change any number, and do not cite a paper you have not checked. Every claim must
  follow from a file in the repository.
- Appendix A (FREC formulation) is a teammate's text. Do not rewrite it; it may be moved or cut.
- MoNaCo data must stay private (anonymous repository: code and our own data only).
- Models available now:
  - Sail: GLM-5.3, GLM-5.3-Flash, DeepSeek-V4-Flash and V4.1-Flash, Qwen3.6-35B-A3B,
    Kimi-K3.1-Pro, Gemma-4.
  - Fireworks: Kimi-K3, Qwen3.8-Max, gpt-oss-120b. About $78 is left.
  - DeepSeek-V4-Pro is no longer served.
  - No new OpenAI or Claude spending.
  - GPUs (four 48 GB) can be used for small RL or open-model runs.
- Style rules from Alan's professor:
  - no defensive hedging; each caveat stated once;
  - claim-first paragraphs;
  - one claim per figure;
  - readable tables;
  - no needless dashes, colons or bold;
  - no "rather than";
  - no figurative sentences in which a concept acts ("the format decides ...");
  - every term defined before use, under one name.
- Claude cannot read other models' reasoning traces (a safeguard blocks it). Any further reasoning
  analysis has to be done by Codex or a human.

## 4. Questions

Answer each, in this order.

1. **Storyline.**
   - Does the three-cause framing hold on the current evidence?
   - Propose the main claim in one sentence, and the title.
   - How should cause 2 be stated honestly, given the mixed evidence?
   - Are there better causes to test, or a better order? For example: noticing, then belief that
     nothing is missing, then no place to say it. Or a split between "instruction" and "place".
   - What is the contribution relative to FAIL-TaLMs, the TA's paper (2511.09222), and the
     closest work on tool-side refusals (Chandradevan et al.)?
2. **Section plan for 8 pages.**
   - For each section, what stays, what moves to the appendix and what is cut. Cover the hooks,
     the single hooks, the RL arms C2/D2/D4, the released Search-R1 checkpoints, FREC, the PRS
     set and the pilots.
   - What do figures and tables look like? One claim each, in argument order.
3. **Weak points a reviewer would attack, and the experiment that answers each one.** Rank them as
   must, should or nice. For each, give the models, the number of episodes, the cost from the
   per-episode costs in `docs/experiment_plan.md` and `results/analysis_1201/README.md`, and the
   result that would change the story. Candidates we already see:
   - **A control for the probe.** Ask the same question after N episodes, where nothing failed.
     If models also answer "No" there, the probe shows nothing. Replaying the saved N episodes
     (`runs/*_set/<tag>/N_screen.jsonl` or `N_brief_all.jsonl`) costs about $3.
   - **A human check of a sample of the Codex reasoning labels.**
   - **A field name that does not invite caveats.** Use a second free-text field such as "details"
     in place of "notes", to show that a place, and not the word "notes", lowers silence.
   - **The notes field on the fictional tasks.**
   - **More models on Sail,** to show that the pattern generalizes.
   - **Separating "permission" from "place".** For example, a brief format that allows "not found"
     inside the answer, against the notes field.
4. **Line-level problems in the current draft.** Unclear terms, claims that outrun the evidence,
   repeated caveats and places where the TA could get lost (the retry step, the E1 condition).
   Cite page or line.
5. **A two-week plan to 01-04,** in the order you would do things.
