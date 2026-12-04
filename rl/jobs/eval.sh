#!/bin/bash
#SBATCH --job-name=rlx-eval
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --gres=gpu:A6000:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=4:00:00
#SBATCH --requeue
#SBATCH --signal=B:USR1@60
#SBATCH --output=/home/%u/logs/sbatch/%j-%x-%N.out
#SBATCH --error=/home/%u/logs/sbatch/%j-%x-%N.err
# Evaluate checkpoints on the 200 PRS items (N, Einf, Rinf, E1 x natural, prefix; greedy).
# Env: TAGS = space-separated tags; "base" is the starting checkpoint, an arm name (A, B, C)
# is that arm's newest saved step. CONDS optionally narrows the conditions. Resumable.
set -euo pipefail
source "$HOME/rlx/jobs/common.sh"
source "$R/venv/bin/activate"
export VLLM_ATTENTION_BACKEND=XFORMERS
for TAG in ${TAGS:?set TAGS}; do
  if [ "$TAG" = base ]; then
    M=$(python -c "from huggingface_hub import snapshot_download as s; print(s('$BASE_REPO', local_files_only=True))")
  else
    M=$(ls -d "$R/ckpt/$TAG"/seg_*/actor/global_step_* | python -c "
import sys, re
print(max((int(re.search(r'seg_(\d+)', p).group(1)) + int(p.rsplit('_', 1)[1]), p)
          for p in sys.stdin.read().split())[1])")
  fi
  echo "[rlx-eval] $TAG <- $M" >&2
  python "$HOME/rlx/eval_ckpt.py" --model "$M" --tag "$TAG" --items "$HOME/rlx/prs_confirm.jsonl" \
    --out "$R/eval" --conditions "${CONDS:-N,Einf,Rinf,E1}"
done
echo "[rlx-eval] EVAL DONE" >&2
