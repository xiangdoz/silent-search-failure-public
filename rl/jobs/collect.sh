#!/bin/bash
#SBATCH --job-name=rlx-collect
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=0:20:00
#SBATCH --output=/home/%u/logs/sbatch/%j-%x-%N.out
#SBATCH --error=/home/%u/logs/sbatch/%j-%x-%N.err
# /data/user_data is mounted only on compute nodes: copy small eval outputs to ~/rlx/eval_out
# so they can be fetched from the login node; report space; optionally delete the smoke
# checkpoint (CLEAN_SMOKE=1, path-guarded).
set -euo pipefail
source "$HOME/rlx/jobs/common.sh"
mkdir -p "$HOME/rlx/eval_out"
cp -p "$R"/eval/*.jsonl "$HOME/rlx/eval_out/" 2>/dev/null || true
ls -la "$HOME/rlx/eval_out"
if [ "${CLEAN_SMOKE:-0}" = 1 ] && [ -d "$R/ckpt/smoke" ]; then
  case "$R/ckpt/smoke" in /data/user_data/$USER/rlx/ckpt/smoke) rm -rf "$R/ckpt/smoke"; echo "deleted smoke ckpt";; esac
fi
du -sh "$R"/* 2>/dev/null || true
echo "user_data total: $( { du -s --block-size=1G /data/user_data/$USER 2>/dev/null || true; } | cut -f1) GB"
