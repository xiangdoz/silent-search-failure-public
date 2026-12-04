# Review request for Codex (12/02): final check of the course report before submission

Please write your answer to `docs/codex_review_1202.md`. Write the review in Traditional Chinese
(Alan reads it), and give every proposed paper edit in English as an exact replacement (see
section 5). Cite a file path for every number you check. Do not edit `paper/` or any other file
except your review, and do not run anything that calls a paid API.

## 1. Situation

- CMU 11-768 (AI Agents) course project report, due Fri 2026-12-04 23:59 (late days to 12-07).
  Team: Alan Zhang, Yuechen Yang (YYC), Jimmy Liu. Graded on clarity and completeness of the
  required sections, motivation and scope, quality of implementation and experiments, and depth of
  analysis.
- Source: `paper/acl_latex.tex`, `paper/custom.bib`; compiled PDF: `paper/acl_latex.pdf`. These are
  identical to the Overleaf version that will be submitted (Overleaf compiles with 0 errors, 18
  pages).
- Title: "Search Agents Leave Failed Lookups Out of Their Answers".
- This is a re-review. Your 12/01 review (`docs/codex_review_1201.md`) asked for a major revision:
  frame the paper as questions, report the probe as separate measures, and run three things: an N
  control for the probe, a human check, and a field x permission experiment. All three are done.
  Check whether the paper now uses them correctly.

## 2. Storyline now

The question is why search agents leave a failed lookup out of the answer. The paper tests three
explanations.

1. **The agent does not notice.** Rejected.
   - Codex reasoning labels: 264/339 silent episodes say that the record was not found.
   - Human check of those labels on 90 episodes: kappa 0.89 for "noticed".
   - Follow-up question: the model names the hidden record in 470/474. After N episodes the same
     question draws a false "missing" claim in 6-42/100.
2. **The agent fills the gap from memory, so nothing seems missing.** Only partly true.
   - It is the most common route.
   - On fictional tasks, where memory cannot help, models are still silent on 13-29 of 30.
3. **The answer gives no permission and no place to report.** Holds.
   - One permission sentence lowers silence on broad tasks from 22/21 to 1 of 40.
   - On chains, permission plus a separate field is needed: 47 to 19 and 50 to 5 of 50.
   - With a notes field, silence on fictional tasks is 0/30.
   - RL counterpart: an exact-match reward removes "unknown", and paying for "unknown" only after a
     failed retry restores it.

Discussion: disclosing a failure does not make the answer supported.

## 3. Where the numbers come from

Each section, table and figure is mapped to its result README and script in the table "Where each
result in the report comes from" in `README.md`. Main files:

- `results/analysis_1201/README.md`, sections 1-8 (probe, free format, fictional tasks, reasoning
  labels, probe N control, fictional notes and Gemma, factorial, human check).
- `results/hooks/README.md`, `results/answer_format/README.md`, `results/multi_hop/README.md`,
  `results/rl/README.md`, `results/stats/README.md`, `results/frec_final/CONSOLIDATED_SUMMARY.md`.
- `experiments/count_searched_hidden.py` (Sec. 5.2, "searched for the hidden record").
- `experiments/human_check_agreement.py` and `runs/human_check/agreement_1202.txt` (kappas).

## 4. What to check

1. **Course requirements.** The report must have these sections:
   - Abstract (question, why it matters, approach, findings, contribution)
   - Introduction
   - Related Work
   - Data (sources, sizes, domains, splits, filtering)
   - Method (baselines, design choices, setup and metrics, models, harness, tools, inference or
     training procedure, compute budget, hyperparameters)
   - Results (tables, plots, examples, baselines, significance, failures)
   - Discussion
   - Conclusion & Future Work
   - Limitations
   - Ethical Considerations
   - Team Member Contributions

   Other rules:
   - ACL format, 6-9 pages of main text, maximum 9.
   - References and the appendix do not count toward the limit.
   - The appendix holds supporting material, not essential claims.

   Flag anything missing or thin.
2. **Every number** in the abstract, introduction, results, discussion and conclusion: does it match
   its source file? List mismatches with file and line.
3. **Logic.** Does each of the three explanations get a fair test? Is any claim stronger than the
   evidence? Examples to check:
   - claims about "the models" that rest on only three models;
   - the probe used as primary evidence anywhere;
   - Codex labels or subagent labels called human.
4. **Storyline and structure.** Does the order of Sections 5.2-5.5 follow the three explanations?
   Does the RL section (5.5) still fit? The TA said it overlaps his paper (arXiv 2511.09222), which
   is cited in Related Work. Does FREC (YYC's method) get enough of a place in the main text?
   Currently it has a Method paragraph, a Discussion sentence and Appendices A and B.
5. **Writing.** The professor flags these patterns as "auto-research" style:
   - defensive repetition of caveats;
   - tiny tables;
   - dashes and colons in prose;
   - needless bold;
   - one-claim-per-paragraph violations;
   - figures without a single claim;
   - terms used before they are defined, or under two names.
6. **Anything a grader or TA would mark down** that is not covered above.

## 5. Constraints on proposed edits

- **Page budget.** The main text through Team Member Contributions ends at the bottom of page 9,
  and References start on page 10. There is about one free line.
  - Every edit to the main text must keep or reduce its length.
  - If you propose an addition, propose a cut of at least equal length with it.
  - Give the net character change of all your main-text edits.
- **YYC's text.** Do not propose edits inside the appendix "FREC Formulation"; it is YYC's text.
- **Content.** Never change a number unless the source file shows it is wrong. Do not use the word
  "frozen". Never call model labels "human annotation".
- **Format of each edit.** Give each edit as:
  - section;
  - OLD (an exact substring of `paper/acl_latex.tex`, unique in the file);
  - NEW;
  - reason;
  - character delta.

  Check that each OLD occurs exactly once.
- **Priority.** Split your findings into: must fix before submission; should fix; optional.
  Fewer, high-value edits are better than many small ones.

## 6. Known open points (decide whether they matter)

- Table 1 and Figure 2 have no confidence intervals. Day-to-day drift is up to 19 points:
  DeepSeek-V4-Pro chains were 37 on one day and 56 on another.
- FREC results appear only in Appendix A, with a summary sentence in the Discussion.
- The fictional-task table (Table 4) sits in Appendix D. Its numbers are also in the text of
  Sec. 5.3 and 5.4.
- Sec. 5.5 says "nearly every" unsupported answer in a blind sample labeled by Claude Opus 5.5, with
  no count.
- The text in Figure 1 is small.
