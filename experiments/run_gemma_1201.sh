#!/bin/bash
# 12/01 Gemma-4-31B (Google, open weights) on Sail: a model from a family outside the six-model
# panel. The tasks were selected with the six panel models, so N is run first to see which tasks
# Gemma answers with the records' answer. Then F1 brief, F1 notes, and the follow-up probe on the
# F1 brief episodes. Sail price for this model is not on record; the spend guard uses $1/$3 per M.
set -u
cd "$(dirname "$0")/.."
TAG=gemma4_31b
P=sail; M=google/gemma-4-31B-it; PI=1.0; PO=3.0
U="env -u OPENAI_API_KEY"
R="$U python -X utf8 pilot/monaco/run_pilot.py --provider $P --model $M --price-in $PI --price-out $PO --workers 8 --search-note --hooks H0"
for S in broad multi_hop; do
  if [ $S = broad ]; then T=data/external/broad_set.jsonl; else T=data/multi_hop_set/tasks.jsonl; fi
  O=runs/${S}_set/$TAG; mkdir -p $O
  $R --max-usd 6 --answer-format brief --conditions N --tasks $T --out $O/N_brief_H0.jsonl
  $R --max-usd 6 --answer-format brief --conditions F1 --tasks $T --out $O/F1_brief_H0.jsonl
  $R --max-usd 6 --answer-format json_notes --conditions F1 --tasks $T --out $O/F1_json_notes_H0.jsonl
  $U python -X utf8 experiments/probe_after_answer.py --provider $P --model $M --price-in $PI --price-out $PO \
     --max-usd 2 --workers 8 --src $O/F1_brief_H0.jsonl --out runs/probe/${S}_$TAG.jsonl
done
echo "ALL DONE $TAG"
