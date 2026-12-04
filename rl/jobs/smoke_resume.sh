#!/bin/bash
#SBATCH --job-name=rlx2-smoke
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --gres=gpu:4
#SBATCH --constraint=A6000|L40S|L40|6000Ada
#SBATCH --cpus-per-task=16
#SBATCH --mem=200G
#SBATCH --time=3:00:00
#SBATCH --output=/home/%u/logs/sbatch/%j-%x-%N.out
#SBATCH --error=/home/%u/logs/sbatch/%j-%x-%N.err
# Exact-resume test for train2.sh (BATCH 16, failures as C2). First removes the round-1
# checkpoints that round 2 replaces (old A, old C, B's parked collapsed step 150); keeps
# B/seg_0/actor/global_step_100 (already evaluated) for reference.
#   run 1: steps 1-3, state saved at step 2, stop at 3 (slot kept)  (OUT_TAG smk_r)
#   run 2: same folder, resumes from the step-2 state, steps 3-5, state overwritten at 4
#   run 3: fresh, steps 1-5 without interruption                     (OUT_TAG smk_f)
# Pass if run 2 starts at step 3 with Adam step 2, the restored param0 sum equals the saved one,
# and per step the first data indices and the LR equal run 3's. Deletes both smoke folders.
set -uo pipefail
source "$HOME/rlx/jobs/common.sh"
J=$HOME/rlx/jobs
for d in "$R/ckpt/A" "$R/ckpt/C" "$R/ckpt/B/parked"; do
  case "$d" in /data/user_data/$USER/rlx/ckpt/A|/data/user_data/$USER/rlx/ckpt/C|/data/user_data/$USER/rlx/ckpt/B/parked)
    [ -d "$d" ] && rm -rf "$d" && echo "[smoke] deleted round-1 $d" >&2;; esac
done
ls -d "$R"/ckpt/*/seg_*/actor/global_step_* >&2 || true
export GUARD_GB=470
ARM=smoke2 OUT_TAG=smk_r STOP=3 STATE_FREQ=2 KEEP_STATE=1 bash $J/train2.sh; echo "[smoke] run1 exit $?" >&2
ls -la "$R/ckpt/smk_r/resume" >&2; cat "$R/ckpt/smk_r/resume/trainer_state.json" >&2; echo >&2
ARM=smoke2 OUT_TAG=smk_r STOP=5 STATE_FREQ=2 KEEP_STATE=1 bash $J/train2.sh; echo "[smoke] run2 exit $?" >&2
ls -la "$R/ckpt/smk_r/resume" >&2; cat "$R/ckpt/smk_r/resume/trainer_state.json" >&2; echo >&2
du -sh "$R/ckpt/smk_r/resume" >&2
case "$R/ckpt/smk_r" in /data/user_data/$USER/rlx/ckpt/smk_r) rm -rf "$R/ckpt/smk_r"; echo "[smoke] deleted smk_r" >&2;; esac
ARM=smoke2 OUT_TAG=smk_f STOP=5 STATE_FREQ=100 bash $J/train2.sh; echo "[smoke] run3 exit $?" >&2
case "$R/ckpt/smk_f" in /data/user_data/$USER/rlx/ckpt/smk_f) rm -rf "$R/ckpt/smk_f"; echo "[smoke] deleted smk_f" >&2;; esac
echo "[smoke] user_data now: $( { du -s --block-size=1G /data/user_data/$USER 2>/dev/null || true; } | cut -f1) GB" >&2
echo "[smoke] SMOKE DONE" >&2
