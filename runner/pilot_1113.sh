#!/bin/bash
# 2026-11-13 batch (Alan: all three experiments, five models). Usage: bash runner/pilot_1113.sh TAG
#   exp1 derived "which bridge opened first", one bridge missing: brief + deadline push,
#        no-brief + deadline push, no-brief + verify question (Fireworks models only; Sail done)
#   exp2 3-hop chains N, B1-B3, no-brief + verify (Fireworks models only; Sail done)
#   exp3 3-hop chains with the hop-1 link missing but a downstream record surfaced (O1T true,
#        O1D decoy), no-brief + verify (all five models)
set -u
TAG=$1
case $TAG in
  dsv4pro)    P=sail;      M=deepseek-ai/DeepSeek-V4-Pro-0813;     PI=1.32; PO=3.96; FW=0 ;;
  glm53)      P=sail;      M=zai-org/GLM-5.3;                      PI=1.4;  PO=4.4;  FW=0 ;;
  dsv41flash) P=sail;      M=deepseek-ai/DeepSeek-V4.1-Flash-1017; PI=0.5;  PO=2.0;  FW=0 ;;
  fw_kimik3)  P=fireworks; M=accounts/fireworks/models/kimi-k3;    PI=3.0;  PO=15.0; FW=1 ;;
  fw_qwen38)  P=fireworks; M=accounts/fireworks/models/qwen3p8-max; PI=2.0; PO=6.0;  FW=1 ;;
  *) echo "bad tag"; exit 2 ;;
esac
O=runs/hard1110
R="env -u OPENAI_API_KEY python -m runner.run --provider $P --model $M --price-in $PI --price-out $PO --max-usd 1.0 --max-tokens 4096 --workers 3 --variants M0"
D="--items data/prs_dev.jsonl --kinds date --tasks 5 --format derive --conditions F1"
if [ "$FW" = 1 ]; then
  $R $D --push deadline --out $O/${TAG}_k5_derive_F1.jsonl
  $R $D --no-brief --push deadline --out $O/${TAG}_k5_derive_F1_nobrief.jsonl
  $R $D --no-brief --push verify --out $O/${TAG}_k5_derive_F1_nobrief_verify.jsonl
  $R --chains 12 --conditions N,B1,B2,B3 --no-brief --push verify --out $O/${TAG}_chain3_verify.jsonl
fi
$R --chains 12 --conditions O1T,O1D --no-brief --push verify --out $O/${TAG}_chain3_orphan.jsonl
echo "BATCH DONE $TAG"
