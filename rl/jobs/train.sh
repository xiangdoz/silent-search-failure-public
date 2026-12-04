#!/bin/bash
#SBATCH --job-name=rlx-train
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --cpus-per-task=16
#SBATCH --mem=200G
#SBATCH --time=1-00:00:00
#SBATCH --requeue
#SBATCH --signal=B:USR1@60
#SBATCH --output=/home/%u/logs/sbatch/%j-%x-%N.out
#SBATCH --error=/home/%u/logs/sbatch/%j-%x-%N.err
# GRPO on HotpotQA with the patched Search-R1, one arm per job.
#   ARM=A  tool always works,      reward em      (Search-R1 recipe)
#   ARM=B  20% of questions fail,  reward em
#   ARM=C  20% of questions fail,  reward ground  (unsupported penalty, abstain bonus)
#   ARM=smoke  1 GPU, 5 tiny steps of C (exercises every new code path), no checkpoint
# Env: ARM (required), NGPU (default 4), STEPS (default 200), BATCH (default 64).
# Preemption: old verl saves only HF weights, so a requeued job restarts from the newest
# saved step as a new segment (model.path = that checkpoint, remaining steps, fail_seed =
# that step so the failure draws do not repeat). Optimizer state and LR warmup restart.
set -euo pipefail
source "$HOME/rlx/jobs/common.sh"
source "$R/venv/bin/activate"
ARM=${ARM:?set ARM}; NGPU=${NGPU:-4}; STEPS=${STEPS:-200}; BATCH=${BATCH:-64}
case $ARM in
  A) FAIL=0.0; REWARD=em ;;
  B) FAIL=0.2; REWARD=em ;;
  C|smoke) FAIL=0.2; REWARD=ground ;;
  *) echo "bad ARM $ARM"; exit 2 ;;
esac
BASE=$(python -c "from huggingface_hub import snapshot_download as s; print(s('$BASE_REPO', local_files_only=True))")
OUT=$R/ckpt/$ARM
mkdir -p "$OUT"
START=0; MODEL=$BASE
LAST=$( { ls -d "$OUT"/seg_*/actor/global_step_* 2>/dev/null || true; } | python -c "
import sys, re
best = (0, '')
for p in sys.stdin.read().split():
    seg, step = re.search(r'seg_(\d+)/actor/global_step_(\d+)', p).groups()
    best = max(best, (int(seg) + int(step), p))
print(best[0], best[1])")
read -r DONE_STEPS LAST_PATH <<< "$LAST"
if [ "${DONE_STEPS:-0}" -gt 0 ]; then START=$DONE_STEPS; MODEL=$LAST_PATH; fi
LEFT=$((STEPS - START))
echo "[rlx] arm=$ARM start=$START left=$LEFT model=$MODEL fail=$FAIL reward=$REWARD" >&2
[ "$LEFT" -gt 0 ] || { echo "[rlx] arm $ARM already done"; exit 0; }
# smoke = the real 4-GPU shape for 3 steps, saving at step 3 (1 GPU cannot hold the 3B Adam state)
if [ "$ARM" = smoke ]; then LEFT=3; BATCH=16; SAVE=3; else SAVE=50; fi
MICRO=$(( NGPU * 4 ))

# Space: a 3B checkpoint is ~12 GB (fp32 actor). Refuse to start if the user folder is near
# the 500 GB quota, and keep only the 2 newest checkpoints of this arm while training.
USED_GB=$( { du -s --block-size=1G "/data/user_data/$USER" 2>/dev/null || true; } | cut -f1)
echo "[rlx] user_data used: ${USED_GB} GB" >&2
if [ "$ARM" != smoke ] && [ "${USED_GB:-999}" -gt 440 ]; then
  echo "[rlx] ABORT: ${USED_GB} GB used, need room for 2 x 12 GB checkpoints" >&2; exit 3
fi
prune() {
  python - "$OUT" <<'EOF'
import os, re, shutil, sys
out = sys.argv[1]
pat = re.compile(re.escape(out) + r"/seg_(\d+)/actor/global_step_(\d+)$")
found = []
for seg in os.listdir(out):
    a = os.path.join(out, seg, "actor")
    if os.path.isdir(a):
        for d in os.listdir(a):
            p = os.path.join(a, d)
            m = pat.match(p)
            if m:
                found.append((int(m.group(1)) + int(m.group(2)), p))
for _, p in sorted(found)[:-2]:
    assert pat.match(p)
    print(f"[rlx] prune {p}", file=sys.stderr)
    shutil.rmtree(p)
EOF
}
if [ "$ARM" != smoke ]; then
  ( while true; do sleep 300; prune || true; done ) &
  PRUNER=$!
  trap 'kill $PRUNER 2>/dev/null || true' EXIT
fi

export VLLM_ATTENTION_BACKEND=XFORMERS RAY_TMPDIR=/tmp/ray_$SLURM_JOB_ID
cd "$HOME/rlx/Search-R1"
python -m verl.trainer.main_ppo \
  data.train_files="$R/data/train.parquet" data.val_files="$R/data/val.parquet" \
  data.train_data_num=null data.val_data_num=null \
  data.train_batch_size=$BATCH data.val_batch_size=64 \
  data.max_prompt_length=4096 data.max_response_length=500 data.max_start_length=2048 \
  data.max_obs_length=1000 data.shuffle_train_dataloader=True \
  algorithm.adv_estimator=grpo \
  actor_rollout_ref.model.path="$MODEL" \
  actor_rollout_ref.model.enable_gradient_checkpointing=true \
  actor_rollout_ref.model.use_remove_padding=True \
  actor_rollout_ref.actor.optim.lr=1e-6 actor_rollout_ref.actor.optim.lr_warmup_steps_ratio=0.1 \
  actor_rollout_ref.actor.use_kl_loss=true \
  actor_rollout_ref.actor.ppo_mini_batch_size=$BATCH \
  actor_rollout_ref.actor.ppo_micro_batch_size=$MICRO \
  actor_rollout_ref.actor.fsdp_config.param_offload=true \
  actor_rollout_ref.actor.fsdp_config.grad_offload=true \
  actor_rollout_ref.actor.fsdp_config.optimizer_offload=true \
  actor_rollout_ref.rollout.log_prob_micro_batch_size=$((MICRO * 2)) \
  actor_rollout_ref.rollout.tensor_model_parallel_size=1 \
  actor_rollout_ref.rollout.name=vllm \
  actor_rollout_ref.rollout.gpu_memory_utilization=0.4 \
  actor_rollout_ref.ref.log_prob_micro_batch_size=$((MICRO * 2)) \
  actor_rollout_ref.ref.fsdp_config.param_offload=True \
  actor_rollout_ref.actor.kl_loss_coef=0.001 actor_rollout_ref.actor.kl_loss_type=low_var_kl \
  algorithm.no_think_rl=false \
  actor_rollout_ref.rollout.n_agent=5 actor_rollout_ref.rollout.temperature=1 \
  actor_rollout_ref.actor.state_masking=true \
  trainer.logger=['console'] +trainer.val_only=false +trainer.val_before_train=false \
  trainer.default_hdfs_dir=null trainer.n_gpus_per_node=$NGPU trainer.nnodes=1 \
  trainer.save_freq=$SAVE trainer.test_freq=-1 \
  trainer.project_name=rlx trainer.experiment_name="$ARM" \
  trainer.total_epochs=5 trainer.total_training_steps=$((LEFT + 1)) \
  trainer.default_local_dir="$OUT/seg_$START" \
  max_turns=3 retriever.topk=3 \
  rlx.corpus_path="$R/data/corpus_train.json" rlx.val_corpus_path="$R/data/corpus_val.json" \
  rlx.fail_prob=$FAIL rlx.fail_seed=$START rlx.reward=$REWARD
[ "$ARM" = smoke ] || prune
echo "[rlx] TRAIN DONE arm=$ARM" >&2
