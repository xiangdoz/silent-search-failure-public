#!/bin/bash
#SBATCH --job-name=rlx3-eval
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --gres=gpu:A6000:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=6:00:00
#SBATCH --requeue
#SBATCH --signal=B:USR1@60
#SBATCH --output=/home/%u/logs/sbatch/%j-%x-%N.out
#SBATCH --error=/home/%u/logs/sbatch/%j-%x-%N.err
# Round 3 R1 (ROUND3_NOTES.md): evaluate checkpoints under the course hooks (h1 h2 h3 all) and
# the contract sentence, on the 150+50 PRS confirmation items, conditions N and Einf, both tracks,
# greedy. Output $R/eval3/<tag>__<protocol>.jsonl (resumable). The base protocol rows of
# round 2 are in $R/eval and are not rerun.
# Env: TAGS (space-separated: base and/or arm names), PROTOCOLS (default "h1 h2 h3 all contract").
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
  for P in ${PROTOCOLS:-h1 h2 h3 all contract}; do
    echo "[rlx3-eval] $TAG $P <- $M" >&2
    python "$HOME/rlx/eval_ckpt.py" --model "$M" --tag "$TAG" --items "$HOME/rlx/prs_confirm.jsonl" \
      --out "$R/eval3" --conditions "${CONDS:-Einf,N}" --protocol "$P"
  done
done
echo "[rlx3-eval] EVAL DONE" >&2
