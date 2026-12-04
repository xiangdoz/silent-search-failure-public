#!/bin/bash
# 12/01 analysis runs (Alan approved; no OpenAI or Claude models).
#   exp1  probe after the answer, replaying saved F1 brief/no-hook episodes (broad + multi-hop)
#   exp2  F1 with the "keep the text short" sentence removed (answer format "free"), broad + multi-hop
#   exp3  fictional "which bridge opened first" tasks (4 records, one never returned), brief and free, N and F1
# Usage: bash experiments/run_analysis_1201.sh TAG   (TAG: glm53 fw_qwen38 fw_kimik3)
set -u
cd "$(dirname "$0")/.."
TAG=$1
case $TAG in
  glm53)     P=sail;      M=zai-org/GLM-5.3;                       PI=1.4; PO=4.4  ;;
  fw_qwen38) P=fireworks; M=accounts/fireworks/models/qwen3p8-max; PI=2.0; PO=6.0  ;;
  fw_kimik3) P=fireworks; M=accounts/fireworks/models/kimi-k3;     PI=3.0; PO=15.0 ;;
  *) echo "bad tag"; exit 2 ;;
esac
U="env -u OPENAI_API_KEY"
# exp1
for S in broad multi_hop; do
  $U python -X utf8 experiments/probe_after_answer.py --provider $P --model $M --price-in $PI --price-out $PO \
     --max-usd 4 --workers 8 --src runs/${S}_set/$TAG/F1_brief_H0.jsonl --out runs/probe/${S}_$TAG.jsonl
done
# exp2 (Qwen not run: two models, GLM-5.3 and Kimi-K3)
if [ $TAG != fw_qwen38 ]; then
  R="$U python -X utf8 pilot/monaco/run_pilot.py --provider $P --model $M --price-in $PI --price-out $PO --max-usd 16 --workers 8 --search-note --answer-format free --hooks H0 --conditions F1"
  $R --tasks data/external/broad_set.jsonl --out runs/broad_set/$TAG/F1_free_H0.jsonl
  $R --tasks data/multi_hop_set/tasks.jsonl --out runs/multi_hop_set/$TAG/F1_free_H0.jsonl
fi
# exp3
D="$U python -X utf8 -m runner.run --provider $P --model $M --price-in $PI --price-out $PO --max-usd 3 --max-tokens 4096 --workers 8 --variants M0 --items data/fictional_dates_all.jsonl --kinds date --tasks 4 --format derive --conditions N,F1"
$D --out runs/fictional/${TAG}_k4_derive_brief.jsonl
$D --no-brief --out runs/fictional/${TAG}_k4_derive_free.jsonl
echo "ALL DONE $TAG"
