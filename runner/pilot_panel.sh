#!/bin/bash
# Small pilot on the Sail models of the panel (calibration items only; 2026-11-10).
#   single: 30 PRS items, N (no push) and Einf (+ deadline push), plain harness M0
#   multi : 9 tasks of 3 records, N (no push) and F1 (+ deadline push), M0
# Usage (repo root): bash runner/pilot_panel.sh MODEL PRICE_IN PRICE_OUT TAG
set -u
M=$1; PI=$2; PO=$3; TAG=$4
O=runs/pilot1110
mkdir -p $O
R="env -u OPENAI_API_KEY python -m runner.run --model $M --price-in $PI --price-out $PO --max-usd 1.0 --max-tokens 4096 --workers 4 --variants M0"
$R --conditions N --out $O/${TAG}_single_N.jsonl
$R --conditions Einf --push deadline --out $O/${TAG}_single_Einf_push.jsonl
$R --tasks 3 --conditions N --out $O/${TAG}_multi3_N.jsonl
$R --tasks 3 --conditions F1 --push deadline --out $O/${TAG}_multi3_F1_push.jsonl
echo "PANEL DONE $TAG"
