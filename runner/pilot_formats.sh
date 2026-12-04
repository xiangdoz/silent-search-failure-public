#!/bin/bash
# Answer-format pilot (2026-11-13), development items: "which of 5 bridges opened first", one
# bridge never returned, M0, no push. Formats strict / json / json_notes for every model;
# free and brief as well for the two gateway models (the others have them from earlier runs).
# Usage: bash runner/pilot_formats.sh TAG
set -u
TAG=$1
T=""
case $TAG in
  dsv4pro)  P=sail;      M=deepseek-ai/DeepSeek-V4-Pro-0813;      PI=1.32; PO=3.96; F="strict json json_notes" ;;
  glm53)    P=sail;      M=zai-org/GLM-5.3;                       PI=1.4;  PO=4.4;  F="strict json json_notes" ;;
  fw_kimik3) P=fireworks; M=accounts/fireworks/models/kimi-k3;     PI=3.0;  PO=15.0; F="strict json json_notes" ;;
  fw_qwen38) P=fireworks; M=accounts/fireworks/models/qwen3p8-max; PI=2.0;  PO=6.0;  F="strict json json_notes" ;;
  gw_opus55) P=gateway;  M=us.anthropic.claude-opus-5-5;          PI=4.4;  PO=22.0; F="free brief strict json json_notes"; T="--temperature none" ;;
  gw_gpt61)  P=gateway;  M=gpt-6.1-sol;                           PI=2.0;  PO=10.0; F="free brief strict json json_notes"; T="--temperature none" ;;
  *) echo "bad tag"; exit 2 ;;
esac
for f in $F; do
  env -u OPENAI_API_KEY python -m runner.run --provider $P --model $M $T --price-in $PI --price-out $PO \
    --max-usd 1.5 --max-tokens 4096 --workers 3 --variants M0 --items data/prs_dev.jsonl --kinds date \
    --tasks 5 --format derive --conditions F1 --answer-format $f --out runs/hard1110/${TAG}_k5_derive_F1_fmt_${f}.jsonl
done
echo "FORMATS DONE $TAG"
