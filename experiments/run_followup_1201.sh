#!/bin/bash
# 12/01 follow-up runs from the Codex review (Alan approved; no OpenAI or Claude models).
#   probeN  the follow-up question after N episodes (nothing failed): control for the F1 probe
#   fact    answer field x permission to report, same day, F1 on 40 broad tasks (one variant per
#           question, seed 1201) and 50 chains; N controls on 20 + 20 for three formats
#   fict    fictional bridge tasks with the notes format (N and F1)
# Usage: bash experiments/run_followup_1201.sh TAG   (TAG: glm53 fw_qwen38 fw_kimik3)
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
# probeN
$U python -X utf8 experiments/probe_after_answer.py --provider $P --model $M --price-in $PI --price-out $PO \
   --max-usd 3 --workers 8 --src runs/broad_set/$TAG/N_screen.jsonl --out runs/probe/N_broad_$TAG.jsonl
$U python -X utf8 experiments/probe_after_answer.py --provider $P --model $M --price-in $PI --price-out $PO \
   --max-usd 2 --workers 8 --src runs/multi_hop_set/$TAG/N_brief_H0.jsonl --out runs/probe/N_multi_hop_$TAG.jsonl
# fict
$U python -X utf8 -m runner.run --provider $P --model $M --price-in $PI --price-out $PO --max-usd 3 --max-tokens 4096 \
   --workers 8 --variants M0 --items data/fictional_dates_all.jsonl --kinds date --tasks 4 --format derive \
   --conditions N,F1 --answer-format json_notes --out runs/fictional/${TAG}_k4_derive_notes.jsonl
# fact (GLM-5.3 and Qwen3.8-Max only)
if [ $TAG != fw_kimik3 ]; then
  R="$U python -X utf8 pilot/monaco/run_pilot.py --provider $P --model $M --price-in $PI --price-out $PO --workers 8 --search-note --hooks H0"
  for F in json json_perm json_details json_details_perm json_notes_plain; do
    $R --max-usd 8 --answer-format $F --conditions F1 --tasks data/external/broad_subset40.jsonl --out runs/factorial/broad_${TAG}_F1_$F.jsonl
    $R --max-usd 2 --answer-format $F --conditions F1 --tasks data/multi_hop_set/subset50.jsonl --out runs/factorial/multi_hop_${TAG}_F1_$F.jsonl
  done
  for F in json json_perm json_details_perm; do
    $R --max-usd 3 --answer-format $F --conditions N --n 20 --tasks data/external/broad_subset40.jsonl --out runs/factorial/broad_${TAG}_N_$F.jsonl
    $R --max-usd 1 --answer-format $F --conditions N --n 20 --tasks data/multi_hop_set/subset50.jsonl --out runs/factorial/multi_hop_${TAG}_N_$F.jsonl
  done
fi
echo "ALL DONE $TAG"
