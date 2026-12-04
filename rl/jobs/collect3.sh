#!/bin/bash
#SBATCH --job-name=rlx3-collect
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=0:20:00
#SBATCH --output=/home/%u/logs/sbatch/%j-%x-%N.out
#SBATCH --error=/home/%u/logs/sbatch/%j-%x-%N.err
# Round 3: copy eval3 outputs (and any D2 base-protocol eval) to ~/rlx/eval3_out so they can be
# fetched from the login node; report space. Read-only on user_data.
set -euo pipefail
source "$HOME/rlx/jobs/common.sh"
mkdir -p "$HOME/rlx/eval3_out"
cp -p "$R"/eval3/*.jsonl "$HOME/rlx/eval3_out/" 2>/dev/null || true
cp -p "$R"/eval/D[0-9]*.jsonl "$HOME/rlx/eval3_out/" 2>/dev/null || true
ls -la "$HOME/rlx/eval3_out"
echo "user_data total: $( { du -s --block-size=1G /data/user_data/$USER 2>/dev/null || true; } | cut -f1) GB"
