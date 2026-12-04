#!/bin/bash
#SBATCH --job-name=rlx-space
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=0:20:00
#SBATCH --output=/home/%u/logs/sbatch/%j-%x-%N.out
#SBATCH --error=/home/%u/logs/sbatch/%j-%x-%N.err
# Read-only space check (2026-11-13): sizes under /data/user_data/$USER and the rlx checkpoints.
U=/data/user_data/$USER
echo "== df"; df -h "$U" 2>&1 | tail -2
echo "== top level"; du -s --block-size=1G "$U"/* "$U"/.[!.]* 2>/dev/null | sort -rn | head -20
echo "== total"; du -s --block-size=1G "$U" 2>/dev/null
echo "== rlx"; du -s --block-size=1G "$U"/rlx/* "$U"/rlx/.[!.]* 2>/dev/null | sort -rn
echo "== rlx ckpt"; du -s --block-size=1G "$U"/rlx/ckpt/* 2>/dev/null
for d in "$U"/rlx/ckpt/*; do echo "-- $d"; ls -d "$d"/seg_*/actor/global_step_* 2>/dev/null; ls -d "$d"/resume* 2>/dev/null; done
for d in "$U"/rlx/ckpt/*/seg_*/actor/global_step_*; do echo "-- $d"; du -sh "$d" 2>/dev/null; ls "$d" | head -20; done
echo "== home"; du -s --block-size=1G "$HOME" 2>/dev/null; du -s --block-size=1M "$HOME"/rlx "$HOME"/logs 2>/dev/null
echo "SPACE DONE"
