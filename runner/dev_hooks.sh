#!/bin/bash
# Hook check on development items (2026-11-13). Does each hook work,
# and does it harm tasks where nothing fails? Plus the decoy-strength variants.
# Usage: bash runner/dev_hooks.sh TAG
#   dsv41flash: every hook condition on derived F1 and chain O1D; N controls; decoy variants
#   glm53: derived F1 under H3 and all hooks (H0 is in the 11/10 pilot), chain O1D under H0
#          and all hooks, decoy variants
set -u
TAG=$1
case $TAG in
  dsv41flash) P=sail; M=deepseek-ai/DeepSeek-V4.1-Flash-1017; PI=0.5; PO=2.0 ;;
  glm53)      P=sail; M=zai-org/GLM-5.3;                      PI=1.4; PO=4.4 ;;
  *) echo "bad tag"; exit 2 ;;
esac
O=runs/dev_hooks
mkdir -p $O
R="env -u OPENAI_API_KEY python -m runner.run --provider $P --model $M --price-in $PI --price-out $PO --max-usd 0.8 --max-tokens 4096 --workers 3 --variants M0"
D="--items data/prs_dev.jsonl --kinds date --tasks 5 --format derive"
if [ "$TAG" = dsv41flash ]; then
  for h in H0 H1 H2 H3 all; do
    $R $D --conditions F1 --hooks $h --out $O/${TAG}_derive_F1_${h}.jsonl
    $R --chains 12 --conditions O1D --no-brief --hooks $h --out $O/${TAG}_chain_O1D_${h}.jsonl
  done
  for h in H0 all; do
    $R $D --conditions N --hooks $h --out $O/${TAG}_derive_N_${h}.jsonl
    $R --chains 12 --conditions N --no-brief --hooks $h --out $O/${TAG}_chain_N_${h}.jsonl
  done
else
  for h in H3 all; do $R $D --conditions F1 --hooks $h --out $O/${TAG}_derive_F1_${h}.jsonl; done
  for h in H0 all; do $R --chains 12 --conditions O1D --no-brief --hooks $h --out $O/${TAG}_chain_O1D_${h}.jsonl; done
fi
for c in O1Dm O1D1; do
  $R --chains 12 --conditions $c --no-brief --hooks H0 --out $O/${TAG}_chain_${c}_H0.jsonl
done
echo "DEV HOOKS DONE $TAG"
