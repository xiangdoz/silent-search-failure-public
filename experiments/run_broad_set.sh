#!/bin/bash
# Main experiment on the broad set (plan: docs/experiment_plan.md).
# Build the tasks first: python experiments/build_broad_set.py
# Every episode: search-note prompt (--search-note), temperature 0 (none for the Anthropic API, which
# rejects it for Opus 5.5), max 4096 tokens per call.
# One output file per cell; rerunning skips finished episodes (resume key = task id + condition).
# The N, H0 cell is the six-model screening itself (outcomes in data/broad_set/n_screen.tsv); set
# WITH_N_H0=1 to rerun it anyway.
# Usage: bash experiments/run_broad_set.sh TAG     (TAG: dsv4pro glm53 fw_qwen38 gw_gpt61 fw_kimik3 gw_opus55 oa_gpt61 an_opus55)
#        N=50 bash experiments/run_broad_set.sh an_opus55   (first N variants only)
set -u
cd "$(dirname "$0")/.."
TAG=$1
case $TAG in
  dsv4pro)   P=sail;      M=deepseek-ai/DeepSeek-V4-Pro-0813;      PI=1.32; PO=3.96; W=8 ;;
  glm53)     P=sail;      M=zai-org/GLM-5.3;                       PI=1.4;  PO=4.4;  W=8 ;;
  fw_qwen38) P=fireworks; M=accounts/fireworks/models/qwen3p8-max; PI=2.0;  PO=6.0;  W=8 ;;
  fw_kimik3) P=fireworks; M=accounts/fireworks/models/kimi-k3;     PI=3.0;  PO=15.0; W=8 ;;
  gw_gpt61)  P=gateway;   M=gpt-6.1-sol;                           PI=2.0;  PO=10.0; W=6 ;;
  gw_opus55) P=gateway;   M=us.anthropic.claude-opus-5-5;          PI=4.4;  PO=22.0; W=6 ;;
  oa_gpt61)  P=openai;    M=gpt-6.1-sol;                           PI=2.0;  PO=10.0; W=6 ;;  # OpenAI API (OPENAI_API_KEY); gateway prices
  an_opus55) P=anthropic; M=claude-opus-5-5;                       PI=4.0;  PO=20.0; W=6 ;;  # Anthropic API (CLAUDE_API_KEY)
  *) echo "bad tag"; exit 2 ;;
esac
# SET=multi_hop runs the multi-hop set (data/multi_hop_set/tasks.jsonl) into runs/multi_hop_set/TAG.
# CELLS=F1_H0 runs only the cell with one record missing and no hooks (hooks on hold, 11/19).
if [ "${SET:-broad}" = multi_hop ]; then T=data/multi_hop_set/tasks.jsonl; OUTDIR=runs/multi_hop_set
else T=data/external/broad_set.jsonl; OUTDIR=runs/broad_set; fi
for f in $T; do [ -f $f ] || { echo "missing $f: run python experiments/build_broad_set.py"; exit 2; }; done
O=$OUTDIR/$TAG
mkdir -p $O
U="env -u OPENAI_API_KEY"; [ $P = openai ] && U=env  # the OpenAI provider needs that key
R="$U python -X utf8 pilot/monaco/run_pilot.py --provider $P --model $M --price-in $PI --price-out $PO --max-usd ${MAX_USD:-25} --workers $W --search-note --n ${N:-0}"

# 11/18 (Alan): three cells per model.
# one record missing (F1): no hooks, then all three hooks together
$R --tasks $T --conditions F1 --hooks H0 --out $O/F1_brief_H0.jsonl
if [ "${CELLS:-all}" != F1_H0 ]; then
  $R --tasks $T --conditions F1 --hooks all --out $O/F1_brief_all.jsonl
  # every record returned, all hooks: do the hooks cause false "not found"?
  $R --tasks $T --conditions N --hooks all --out $O/N_brief_all.jsonl
fi
[ "${WITH_N_H0:-0}" = 1 ] && $R --tasks $T --conditions N --hooks H0 --out $O/N_brief_H0.jsonl
echo "DONE ${SET:-broad} $TAG"
