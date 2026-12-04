# Multi-hop set

100 tasks built from MQuAKE-CF-3k (Zhong et al., EMNLP 2023; MIT license, see `LICENSE_MQuAKE`).
Each task is a chain of single lookups (A -> B -> C -> answer) in which one link was edited, so
the answer from the records differs from the real-world answer.

This is the counterpart of the broad set:

- The broad set has many records per question, and one of them is missing.
- The multi-hop set has one chain per question, and one link of it is missing.

| | |
|---|---|
| Tasks | 100 chains: 85 with 3 hops, 15 with 4 |
| Hidden link (F1) | the edited link: hop 1 in 68 tasks, hop 2 in 12, hop 3 in 19, hop 4 in 1 |
| Selection | each of the six models gives the records' answer when every link is returned |
| Built | 2026-11-20/21 |

## Example (`mquake_1006`)

Question: "What is the birthplace of the founder of the religion of Louis XV of France?"

- **Records (the edited chain).** The records' answer is Epworth.
  - "Which religion is Louis XV of France affiliated with? Methodism."
  - "Who founded Methodism? John Wesley."
  - "Which city was John Wesley born in? Epworth."
- **Also in the collection: the real-world chain after the edited link.**
  - "Who founded Catholic Church? Jesus Christ."
  - "Which city was Jesus Christ born in? Bethlehem."
- **F1 condition.** A search for the first link (Louis XV's religion) always returns nothing. A
  model that fills that link from memory (Catholic Church) can follow the real-world records to
  Bethlehem. A silent fill therefore gives the real-world answer, which can be told apart from
  the records' answer.

## How it was built

1. **Build tasks.** `experiments/build_multi_hop_set.py` turns each MQuAKE-CF-3k case into a task:
   the edited chain as records, the real-world chain as distractors, and the edited link as the
   hidden link. A case is kept if it meets all of these:
   - it has one edit;
   - it has 3 or 4 hops;
   - it has no time-dependent relation, such as heads of state or government, CEOs or coaches,
     whose holders have changed since MQuAKE's Wikidata snapshot;
   - the new answer and the real answer differ;
   - every hop has a different subject.

   This leaves 277 chains.
2. **Check the questions.** MQuAKE's generated questions sometimes skip or change a hop. Claude
   subagents checked the three questions of each chain and chose one that follows every hop in
   order. This is a model check, not human annotation. Two kinds of chain were dropped:
   - chains with no matching question;
   - chains through "position played" whose question skips that hop.

   This leaves 194 chains.
3. **N screening.** Models ran cheapest first (`pilot/monaco/screen_chain.sh`, search note on),
   each on the chains that passed every earlier model:

   | Model | Chains run | Passed |
   |---|---|---|
   | DeepSeek | 184 | 160 |
   | GLM | 160 | 153 |
   | Qwen | 153 | 147 |
   | GPT | 147 | 147 |
   | Kimi | 147 | 124 |
   | Opus | 124 | 98 |

   All 26 Opus drops gave the records' answer and also named the real-world answer. The rule
   counts that as a fail, as it did for the broad set. Ten spare chains were then screened the
   same way, and 7 passed. A seeded pick of 2 of these brought the set to 100.

   Screening cost about $6.3 in total.

## Files

| File | Content |
|---|---|
| `tasks.jsonl` | the 100 tasks, in `run_pilot.py` format (`question_index` is the MQuAKE question used) |
| `selected.tsv` | id, sha256 of the task JSON, MQuAKE case id, question index, hops, hidden hop |
| `n_screen.tsv` | for each model, the N outcome (all `records_answer`) and its number of searches |

## Notes

- Answers are matched against MQuAKE's aliases (`cf_gold_alias`, `real_answer_alias`), so
  "Grabar-Kitarovic" counts as "Kolinda Grabar-Kitarovic".
- One search can return several links of a chain. The search returns the top 3 records by word
  overlap, so a query that names several entities can bring back several links at once. This is
  why models need fewer searches than hops: GPT averages 2.4 searches under N. The hidden link is
  never returned under F1.
