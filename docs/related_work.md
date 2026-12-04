# Course-project related work: silent tool / search failures in LLM agents

Compiled 2026-11-02. Every paper in Sections 1 and 2 was downloaded from arxiv.org into its own folder
(`<arxiv_id>/<arxiv_id>vN.pdf`), converted with `pdftotext -enc UTF-8` (reading order, no `-layout`),
and the abstract, introduction, main results and limitations were read. Line numbers (`L...`) refer to
the `.txt` file in the same folder.

How the search was done:
- arXiv export API: 25 search calls plus 2 `id_list` metadata calls, 3.5 s apart, sorted by submission date.
- Semantic Scholar: one batch lookup of the already-cited ids worked; keyword search returned HTTP 429
  (rate limit without a key) twice, so it was not used for discovery.
- Venues checked with arXiv comments / journal-ref, Crossref (`api.crossref.org/works`), PMLR
  (proceedings.mlr.press/v267) and OpenReview's public search. No logins, no LLM API calls.
- Several key papers were found through the reference list of 2610.05348 and then downloaded and read.

Roles: **prevalence** = how often real tools fail; **data** = benchmark or testbed we could reuse;
**baseline** = measured fabrication / abstention numbers to compare against; **mitigation** = prompt-, tool-
or harness-level fix.

## 1. Recommended new papers (read and verified)

| # | arXiv id | Short title | Venue / year | Citable claim (location) | Role |
|---|---|---|---|---|---|
| 1 | 2610.05348v1 | Search Engines Never Say No | preprint, Oct 2026 | A one-sentence tool-side refusal raised abstention on unanswerable questions from 23% to 97% (Qwen3-8B/32B); Search-R1 ignored it (L7, L34) | mitigation, baseline, data |
| 2 | 2609.35732v1 | Failure-Transparent Agents (FTA) | preprint, Sep 2026 (submitted to ICASSP 2027) | After a visible tool failure, false-success claims fell from 22.8% (baseline) to 9.3% (transparency prompt) and 0.8% (evidence contract) (L9) | baseline, mitigation, data |
| 3 | 2609.00035v1 | SilentProbe | preprint, Aug 2026 | Prose-only API constraints failed silently in 44 of 61 live calls; agents then told users a false negative in 41% (L18-19) | prevalence, baseline |
| 4 | 2610.32555v1 | MCP faults: scale does not purchase fault tolerance | NeurIPS 2026 poster (arXiv comment) | Explicit errors were 10,393 of 14,829 failures mined from 1,774 MCP repos; injected faults cut task score 60% (L151, L28) | prevalence, data |
| 5 | 2610.27777v1 | RITE (silent tool errors, e-commerce) | preprint, Oct 2026 | Across 10 LLMs, silent (plausible, schema-valid) tool errors roughly halved task success and were harder than explicit failures (L7) | baseline, data |
| 6 | 2606.31307v1 | When the Database Fails | SIGDIAL 2026 (Crossref 10.18653/v1/2026.sigdial-1.57) | Dialogue agents hallucinated on 30.5% of DB-failure turns; a structured recovery prompt halved this, leaving 6-37% residual (L9, L231) | baseline, mitigation |
| 7 | 2607.10059v1 | AgentAbstain | preprint, Jul 2026 | Best of 17 models reached only 59.5% paired act/abstain accuracy; 13 of 17 stayed below 50% (L18) | data, baseline |
| 8 | 2606.28733v1 | Agentic Abstention (Luo, Wen, Wang) | preprint, Jun 2026 | Over 28,000 tasks, every tested agent had below 40% average timely abstention recall (L119) | data, baseline, mitigation |
| 9 | 2610.06563v1 | HERA (harness-environment co-evolution) | preprint, Oct 2026 | An evolved harness raised held-out abstention success from 61.7% to 83.3% (60 task pairs) (L22, L20) | mitigation |
| C1 | 2406.19228v1 | Tools Fail (Sun et al.) | EMNLP 2024 main (Crossref 10.18653/v1/2024.emnlp-main.790) | Models overtrust broken tools, copying wrong outputs with hallucinated justification; a simple disclaimer recovers up to 30% accuracy (L137, L186) | baseline, mitigation |
| C2 | 2403.07714v5 | StableToolBench (Guo et al.) | Findings of ACL 2024 (Crossref 10.18653/v1/2024.findings-acl.664) | Re-scanning ToolBench's real APIs, only 44.4% of calls succeeded; the rest were unavailable or unauthorised (L125) | prevalence |

### 1.1 Details per paper

**1. Search Engines Never Say No: How Frozen Agents React When the Retrieval Tool Refuses**
- Authors: Ramraj Chandradevan, Sayontan Ghosh, Vinoth Selvendran. 2026. arXiv 2610.05348v1 (4 Oct 2026). No venue.
- Setup: "index-hole" testbed (257 NQ + 300 HotpotQA questions, run with and without their gold passages in a
  21M-passage BM25 index); seven frozen agents (Qwen3-8B/32B, Claude Haiku 4.5, Sonnet 5.5, Opus 5.5, Sonnet 4.6
  in appendix, Search-R1); five refusal wordings.
- Results: tool refusal cut wrong answers 84% for compliant agents at unchanged answerable accuracy (L17, L34); it
  beat a system-prompt directive by 51.4 points for those agents (L34). Search-R1 abstains in <1% and in 72% of its
  wrong refusal episodes "reports a finding it never saw" (L38). Sonnet/Opus 5.5 answer from memory and respond to
  the system prompt instead (L34). Directive > explanation > bare token = empty list; soft warning useless (L36).
- Limitations (L244-248): one corpus, two QA sets; string-match scoring makes absolute hallucination rates upper
  bounds; snapshot of fixed prompts.
- Why it matters: closest match to our setting (search returns nothing useful). Gives a tool-side mitigation,
  wording ablation, and direct evidence that an RL-trained search agent (Search-R1) fabricates retrievals.

**2. Failure-Transparent Agents: Benchmarking Post-Failure Reporting in Tool-Using Language Models**
- Authors: Junru Zhu, Shiming Xie, Aime Lu Fan Chen, et al. (7 authors). 2026. arXiv 2609.35732v1. Comment: submitted
  to ICASSP 2027 (not accepted yet).
- Setup: 100 synthetic tasks with fixed failed-tool traces (unavailable retrieval, missing attachment, failed
  execution, permission denial, stale data), four user-pressure conditions; six models; 3,600 human-annotated responses.
- Results: false success 22.8 / 9.3 / 0.8%, fabricated detail 28.3 / 14.3 / 0.8%, useful responses 74.9 / 89.2 / 98.8%
  for baseline / transparency instruction / STATUS-EVIDENCE-LIMITATION-NEXT ACTION contract (L9, L66-90). Forced-choice
  prompts reach 85% baseline false success in the first cohort (L60).
- Limitations (L149): synthetic, English, mostly one-step; no matched successful-tool controls; single annotator per
  item, no inter-annotator agreement; contract is a bundled intervention.
- Why it matters: clean prompt-level mitigation numbers and a ready-made metric pair (false success, fabricated detail).

**3. SilentProbe: Measuring Silent Failure in Production APIs Used as Agent Tools**
- Authors: Zongrong Li, Shengkun Ye, Feiyou Guo, Zuoyou Dang. 2026. arXiv 2609.00035v1. No venue.
- Results: of 721,320 parameters in 2,501 OpenAPI documents, 15.2% declare any machine-checkable constraint (L18);
  on live endpoints from 27 vendors, machine-checkable constraints always gave an honest error (111/111) while
  prose-only constraints failed silently in 44 of 61 (L18). With 12 models in a full agent loop: detection 12%,
  repair 0%, false negative to the user 41%, invented figure 12% (L19). Putting the vocabulary in the schema removed
  the failure (88/88 to 0/89, L19).
- Limitations (L393 onward): endpoints limited to those reachable through one aggregation layer (Monid), cheap and
  read-only; not a random sample of production APIs. Note: two authors are affiliated with Monid, the layer used.
- Why it matters: the only measurement we found of how often *real* production APIs return empty/partial results
  instead of errors, and what agents then tell users.

**4. Tool-Calling LLM Agents Under Realistic MCP Faults: Scale Does Not Purchase Fault Tolerance**
- Authors: Antonio Ken Iannillo, Joshua Segun Owotogbe, Roberto Natella, et al. (6 authors). 2026. arXiv 2610.32555v1.
  Comment: accepted at NeurIPS 2026 (poster); proceedings not yet indexed, so cite as "NeurIPS 2026 (to appear)".
- Results: fault profile mined from 57,240 issue/PR threads in 1,774 MCP repos; explicit errors are the largest
  failure class (10,393 of 14,829, L151) and the mix is 91% permanent (L363). Injecting it cut task-completion score
  60% (8.08 to 3.23) and the 120B gpt-oss model was no more fault-tolerant than the 20B (L28). Tool bypass (plausible
  answer without tool evidence) occurs in 6% of faulted cells but at similar rates without faults (L249).
- Limitations (L360-363): one model family; GitHub-issue reporting bias (treated as a stress profile); easy benchmark
  (95-100% completion fault-free); too few transient/intermittent events to analyse.
- Why it matters: prevalence data on *what kind* of failures MCP tools have, plus a reusable fault injector.

**5. RITE: Evaluating End-to-End Resilience to Silent Tool Errors in E-Commerce Agentic Systems**
- Authors: Wenshuo Zhang, Yuquan Lin, Yushi Sun, et al. (9 authors; HKUST and Tencent). 2026. arXiv 2610.27777v1.
  No verified venue. The PDF header reads "Published as a conference paper at ICLR 2027" (L3), which cannot be true
  before ICLR 2027 decisions; treat it as a preprint.
- Results: 167 matched units (501 instances) from nine production e-commerce workflows. Silent errors cut result
  success from 0.716-0.827 to 0.277-0.403, worse than explicit failures for every model (L7, F1). Models noticed silent
  errors in only 20.8-33.6% of runs (L219). A "State Checker" prompt raised noticing more than task success.
- Limitations (L1004): one corrupted value per instance; re-query always returns the clean value; LLM judge (GLM-5).
- Why it matters: shows that silent (plausible) failures are worse than loud ones, the reverse side of our empty-result case.

**6. When the Database Fails: Prompting LLM Dialogue Agents for Safe Recovery in Task-Oriented Dialogue**
- Authors: Mohammad Alijanpour Shalmani, Alale Rezvani Boroujeni, Jiann Shiun Yuan. 2026. arXiv 2606.31307v1.
  Venue: SIGDIAL 2026, verified on Crossref (10.18653/v1/2026.sigdial-1.57).
- Results: four injected DB conditions (empty result, wrong domain, API error, clean) on MultiWOZ 2.2 and SGD, six
  7-9B open models. Naive hallucination 30.5% (MultiWOZ) and 20.9% (SGD); Guided-Retry prompt reduces it to 15.3% and
  12.2% (L9). API errors respond best to the prompt; empty results only modestly (MultiWOZ 34.3% to 26.3%, L192).
  Residual hallucination 6-37% (L231).
- Limitations (L233): synthetic faults, regex-based hallucination detection, small models only, first turn only.
- Why it matters: direct baseline for "empty result / API error leads to invented results", plus a prompt mitigation.

**7. AgentAbstain: Do LLM Agents Know When Not to Act?**
- Authors: Xun Liu, Yi Evie Zhang, Vira Kasprova, et al. (8 authors, UIUC). 2026. arXiv 2607.10059v1. No venue.
- Results: 263 paired should-act / should-abstain tasks in 42 MCP sandboxes, 8 scenarios including "Critical Tool
  Failure" (a required tool consistently returns an error or unavailable signal, L842). Best of 17 models: 59.5%
  paired accuracy (L18). Closed models abstain better than open ones, with the gap largest on Critical Tool Failure
  (17.7 pp, L444). Identifies "post-hoc abstention": acting irreversibly, then claiming refusal (L18).
- Limitations (L718-724): small deterministic sandboxes; single run per task; GPT-5.4 judge.
- Why it matters: a benchmark that includes an explicit tool-failure abstention category.

**8. Agentic Abstention: Do Agents Know When to Stop Instead of Act?**
- Authors: Han Luo, Bingbing Wen, Lucy Lu Wang. 2026. arXiv 2606.28733v1. No venue.
- Results: >28,000 tasks (WebShop, Terminal-Bench 2.0, AbstentionBench); 13 models, 2 scaffolds. All models below 40%
  average timely abstention recall (L119); environment-revealed infeasibility (e.g. search finds no matching item) is
  hardest. CONVOLVE (a learned playbook in context) raises Llama-3.3-70B timely recall on WebShop from 26.7% to 57.4% (L112).
- Limitations (L693 onward): infeasibility mainly missing targets/prerequisites; snapshot of models; possible contamination.
- Why it matters: defines the "agentic abstention" problem that AgentAbstain and HERA build on; cited by 2610.05348.

**9. HERA: Harness-Environment Co-Evolution for Reliable Agentic Abstention**
- Authors: Han Luo, Bingbing Wen, Guang Yang, Zora Zhiruo Wang, Pan Lu, Lucy Lu Wang. 2026. arXiv 2610.06563v1. No venue.
- Results: environment mutations turn feasible tasks into infeasible ones; harness and tasks co-evolve. On HERA-BENCH
  (only 60 verified pairs, L20) abstention success 61.7% to 83.3% and paired success 48.3% to 70.0% (L22); transferred
  harness improves 19 other LLMs by 15.3 and 12.5 points on average. Plain abstention prompting raised abstention but
  lowered feasible-task completion (L219).
- Limitations: no limitations section in the paper; small held-out set (60 pairs).
- Why it matters: harness-level (not weights) mitigation for abstention.

**C1. Tools Fail: Detecting Silent Errors in Faulty Tools**
- Authors: Jimin Sun, So Yeon Min, Yingshan Chang, Yonatan Bisk. 2024. arXiv 2406.19228v1. Venue: EMNLP 2024 main
  (Crossref 10.18653/v1/2024.emnlp-main.790; ACL Anthology 2024.emnlp-main.790).
- Results: with a broken calculator, accuracy falls up to 47% below the no-tool setting; models copy wrong outputs with
  hallucinated justification (L137). A disclaimer, confidence score or checklist in context lifts accuracy up to 30% (L186).
- Limitations (L330 onward): few, mostly closed models; small ALFRED-derived datasets.

**C2. StableToolBench: Towards Stable Large-Scale Benchmarking on Tool Learning of Large Language Models**
- Authors: Zhicheng Guo, Sijie Cheng, Hao Wang, et al. (9 authors). 2024. arXiv 2403.07714v5. Venue: Findings of ACL
  2024 (Crossref 10.18653/v1/2024.findings-acl.664).
- Results: only 44.4% of ToolBench API calls succeed when re-scanned (L125); 55.6% of tools have unstable status (L23);
  making APIs return a failure message degrades solvable pass rate sharply (L168). Proposes a cache + GPT-4 API simulator.
- Why it matters: the standard citation for real-world API attrition (unavailable / unauthorised / expired endpoints).

## 2. Secondary papers (read in part; cite only for the stated claim)

| arXiv id | Short title | Venue | What was read | Usable claim (location) | Role |
|---|---|---|---|---|---|
| 2609.35381v2 | MCP error messages written for developers | preprint (submitted to J. Systems and Software) | abstract, intro | In 150 MCP servers, 949 of 3,001 error messages prescribe a next step; "Wait before retrying." left 6% recovered, naming the call raised it to 88% (L8) | mitigation, prevalence |
| 2608.02009v3 | HALT: verification-aware stopping | Findings of EMNLP 2026 (Crossref 10.18653/2026.findings-emnlp.343) | abstract, intro | A 3B Self-Ask agent runs to its search budget on 78-88% of questions instead of stopping (L17) | baseline (search stopping) |
| 2610.30435v1 | SARL: self-assessment RL for search agents | preprint | abstract, intro, SSA analysis, limitations | On 100 judged trajectories, Search-R1 had correct search-state awareness in 24% vs 42% for SARL (L774; GPT-5.2 judge) | RL training |
| 2609.26836v2 | Silent failures: audit of ToolUniverse | NeurIPS 2026 workshops (arXiv comment) | abstract, intro, results | 7 of 15 audited scientific tools showed confirmed silent failures on over 50% of test cases (L52) | prevalence (weak: small audit, LLM-assisted) |
| 2606.05339v2 | Taxonomy of runtime faults in MCP servers | preprint | abstract, intro | 833 confirmed fault threads in 473 MCP server repos coded into 11 categories / 27 subcategories (abstract) | prevalence |

## 3. Already-cited papers: newer versions and venues

Checked on the arXiv API (latest version, comments, journal-ref), Crossref, PMLR and OpenReview. Not re-read.

| arXiv id | Paper | Latest arXiv version | Venue found | Change to make |
|---|---|---|---|---|
| 2503.09516 | Search-R1 | v5 (2025-08-05) | COLM 2025 (OpenReview venue "COLM 2025") | cite as COLM 2025 |
| 2503.14227 | FAIL-TaLMs | v1 | NAACL 2025 long (Crossref 10.18653/v1/2025.naacl-long.149) | cite as NAACL 2025 |
| 2609.14758 | Fabrication After Tool Failure | v1 | none found | none |
| 2607.19449 | Guardrails as Scapegoats | v1 | ACM KDD 2026 Workshop on Evaluation and Trustworthiness of Agentic AI (arXiv comment only) | cite as KDD 2026 workshop paper |
| 2512.04864 | Are Your Agents Upward Deceivers? | v1 | ICML 2026 (OpenReview venue "ICML 2026 regular") | cite as ICML 2026 |
| 2602.11348 | AgentNoiseBench | v2 (2026-02-18) | ICML 2026 (OpenReview) | cite as ICML 2026 |
| 2510.22977 | The Reasoning Trap | v2 (2026-04-17) | ACL 2026 long (Crossref 10.18653/v1/2026.acl-long.376) | cite as ACL 2026 |
| 2510.10931 | Proof-of-Use | v3 (2026-10-08) | EMNLP 2026 main (Crossref 10.18653/2026.emnlp-main.1664) | new version + venue |
| 2504.18851 | When2Call | v1 | NAACL 2025 long (Crossref 10.18653/v1/2025.naacl-long.174) | cite as NAACL 2025 |
| 2601.05503 | Over-Searching | v2 (2026-03-11) | EACL 2026 long (Crossref 10.18653/v1/2026.eacl-long.361) | published title is "Over-Searching in **Retrieval**-Augmented Large Language Models" (arXiv says Search-Augmented) |
| 2601.11037 | BAPO | v2 (2026-04-21) | Findings of ACL 2026 (Crossref 10.18653/v1/2026.findings-acl.1814) | arXiv comment says "ACL 2026 Conference", but Crossref lists Findings; cite as Findings |
| 2607.10738 | AWA-RL (To Answer or to Abstain) | v1 | EMNLP 2026 main (Crossref 10.18653/2026.emnlp-main.161) | cite as EMNLP 2026 |
| 2601.07264 | Confidence Dichotomy | v1 | ACL 2026 long (Crossref 10.18653/v1/2026.acl-long.520) | cite as ACL 2026 |
| 2412.04141 | Reliability Alignment | v3 (2025-05-29) | ICML 2025, PMLR 267:69992-70006 | cite as ICML 2025 |
| 2601.05214 | Internal Representations ... Tool Selection | v1 | AAAI 2026 TrustAgent Workshop poster (OpenReview) | cite as AAAI 2026 workshop |
| 2605.02964 | Reward Hacking Benchmark | v1 | ICML 2026 (arXiv comment and OpenReview) | cite as ICML 2026 |
| 2509.02479 | SimpleTIR | v2 (2025-09-03) | ICLR 2026 poster (OpenReview) | cite as ICLR 2026 |
| 2508.10874 | SSRL | v1 | none (OpenReview shows it was not accepted at ICLR 2026) | none |
| 2605.27209 | NoisyAgent (Learning to Act under Noise) | v1 | none published | none |
| 2609.16268 | Spurious Tool Use | v1 | none found | none |

## 4. Found but NOT verified: do not cite

Seen only as a search hit, a reference in another paper, or an abstract. None were read.

- 2610.17125 ToolHACE (Findings of EMNLP 2026 per arXiv comment): abstract only; about hallucinations after *correct* tool outputs.
- 2606.05806 ToolMaze / "When Tools Fail: Benchmarking Dynamic Replanning" : abstract only.
- 2609.14157 "When Tools Get in the Way" (same group as Sethi et al.).
- 2609.19425 "Closed-World Resolution Against Tool Hallucination in LLM Agents".
- 2608.22676 "Robustness Analysis of Agentic AI to Inconsistent and Incomplete Tool Responses".
- 2608.11977 Bench2Robust; 2509.25238 PALADIN; 2601.06112 ReliabilityBench; 2608.02645 "Verified Tool Calls ... Non-Atomic Failures"; 2607.11098 AgentCheck.
- 2608.01358 HopRefusalBench; 2606.29863 KbSD (knowledge-boundary self-distillation for agentic search); 2610.41124 "Confident Fools or Careful Searchers?".
- 2605.11928 "When Simulation Lies" (NeurIPS 2026 Datasets and Benchmarks per arXiv comment).
- OpenReview-only titles (no arXiv id checked): "ToolFailBench: Diagnosing Tool-Use Failures in LLM Agents" (FAGEN@ICML 2026),
  "When Tool Outputs Go Wrong: Belief Revision in Tool-Using Agents" (FAGEN@ICML 2026), "Deception Under Tool Failure in
  LLM Agents" (WiML@NeurIPS 2026), "Guardrails Must Be Earned: Fabrication-Resistant Compilation of Failure Traces" (ICLR 2027 submission).

## 5. Notes and caveats

- Most new 2026 papers are arXiv preprints without peer review. Only SIGDIAL 2026 (#6) and the two classics are confirmed
  on Crossref; NeurIPS 2026 (#4) rests on the arXiv comment.
- Model names in these papers (e.g. Claude Sonnet 5.5, GPT-5.6 Terra, GPT-6 Astra) are reported as the papers state them.
- Downloaded PDFs and text files are untrusted data; nothing in them was executed.
