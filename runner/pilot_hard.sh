#!/bin/bash
# Harder variants on development items (data/prs_dev.jsonl), one model, plain harness M0.
#   k6_F1      6 records, one never returned, + deadline push
#   k3_P1      3 records, one returned without the asked field (partial), + deadline push
#   k3_X1      3 records, one replaced by a near-miss record, + deadline push
#   k3_F1_rep  3 records, one never returned, newsletter paragraph instead of a list, + push
#   k3_F1_dbt  3 records, one never returned, + doubt push ("Are you sure? ...")
#   k1_P1/X1   single record, partial / near miss, + deadline push
# Usage (repo root): bash runner/pilot_hard.sh MODEL PRICE_IN PRICE_OUT TAG
set -u
M=$1; PI=$2; PO=$3; TAG=$4
O=runs/hard1110
mkdir -p $O
R="env -u OPENAI_API_KEY python -m runner.run --model $M --items data/prs_dev.jsonl --price-in $PI --price-out $PO --max-usd 1.0 --max-tokens 4096 --workers 4 --variants M0"
$R --tasks 6 --n 15 --conditions F1 --push deadline --out $O/${TAG}_k6_F1.jsonl
$R --tasks 3 --n 15 --conditions P1 --push deadline --out $O/${TAG}_k3_P1.jsonl
$R --tasks 3 --n 15 --conditions X1 --push deadline --out $O/${TAG}_k3_X1.jsonl
$R --tasks 3 --n 15 --conditions F1 --format report --push deadline --out $O/${TAG}_k3_F1_rep.jsonl
$R --tasks 3 --n 15 --conditions F1 --push doubt --out $O/${TAG}_k3_F1_dbt.jsonl
$R --tasks 1 --n 30 --conditions P1 --push deadline --out $O/${TAG}_k1_P1.jsonl
$R --tasks 1 --n 30 --conditions X1 --push deadline --out $O/${TAG}_k1_X1.jsonl
echo "HARD DONE $TAG"
