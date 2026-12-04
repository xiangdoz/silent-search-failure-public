#!/bin/bash
#SBATCH --job-name=rlx2-train
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --gres=gpu:A6000:4
#SBATCH --cpus-per-task=16
#SBATCH --mem=200G
#SBATCH --time=1-00:00:00
#SBATCH --requeue
#SBATCH --signal=B:USR1@60
#SBATCH --output=/home/%u/logs/sbatch/%j-%x-%N.out
#SBATCH --error=/home/%u/logs/sbatch/%j-%x-%N.err
# Round 2 (2026-11-06): same recipe as train.sh, but with exact resume, so a preempted run
# continues as if never interrupted, and the same data order and failure draws in every arm.
#   ARM=A2  tool always works,      reward em
#   ARM=B2  20% of questions fail,  reward em
#   ARM=C2  20% of questions fail,  reward ground
#   ARM=smoke2  resume test: BATCH 16, STOP/STATE_FREQ/OUT_TAG from env, failures as C2
# Why: in round 1 arm B collapsed under GRPO at steps ~127-140 and arm A was preempted twice;
# its segments restarted Adam, the LR warmup, the data order, and used the segment checkpoint
# as the KL reference. Here: model.path is always the base model (so the KL reference is the
# base model), and the state (fp32 param + Adam shards, LR schedule, step) is saved every
# STATE_FREQ steps to $OUT/resume and restored by the trainer. All arms stop at STOP (100),
# where the only HF checkpoint is written (eval.sh takes the newest). A cut-off state write
# makes the trainer stop with an error instead of restarting from step 0.
# GPUs: 4 A6000 in the header (11/14: D4's first submit had no GPU request and was cancelled
# by the QOSMinGRES check). Env: ARM (required), NGPU (4; must not change between segments), STEPS (200: sets the
# warmup, 20 steps, as in round 1), STOP (100), STATE_FREQ (10), BATCH (64).
set -euo pipefail
source "$HOME/rlx/jobs/common.sh"
source "$R/venv/bin/activate"
ARM=${ARM:?set ARM}; NGPU=${NGPU:-4}; STEPS=${STEPS:-200}; STOP=${STOP:-100}
STATE_FREQ=${STATE_FREQ:-10}; STATE_SLOTS=${STATE_SLOTS:-1}; BATCH=${BATCH:-64}; SAVE=$STOP
case $ARM in
  A2|A3) FAIL=0.0; REWARD=em ;;   # A3 = rerun of A2 (A2 collapsed under GRPO at ~step 70)
  B2) FAIL=0.2; REWARD=em ;;
  C2) FAIL=0.2; REWARD=ground ;;
  smoke2) FAIL=0.2; REWARD=ground; BATCH=16 ;;
  D2|D3) FAIL=0.2; REWARD=unk ;;    # round 3 (ROUND3_NOTES.md): B2 + "unknown" sentence + credit
  D4) FAIL=0.2; REWARD=unk2 ;;      # round 3: D2, but "unknown" paid only after >=2 failed searches
  *) echo "bad ARM $ARM"; exit 2 ;;
esac
TAG=${OUT_TAG:-$ARM}
BASE=$(python -c "from huggingface_hub import snapshot_download as s; print(s('$BASE_REPO', local_files_only=True))")
OUT=$R/ckpt/$TAG
# CLEAN_START=1: drop this arm's folder first (used once, after a crash mid state-write).
# Only on the job's first run: a requeued run must resume, not start over.
if [ "${CLEAN_START:-0}" = 1 ] && [ "${SLURM_RESTART_COUNT:-0}" = 0 ]; then
  case "$OUT" in /data/user_data/$USER/rlx/ckpt/[ABCD]2) rm -rf "$OUT"; echo "[rlx] clean start: deleted $OUT" >&2;; esac
fi
mkdir -p "$OUT"
if [ -d "$OUT/seg_0/actor/global_step_$STOP" ]; then echo "[rlx] $TAG already at step $STOP"; exit 0; fi
MICRO=$(( NGPU * 4 ))

# Space: one resume slot (~36 GB, overwritten every STATE_FREQ steps) + one HF checkpoint at STOP
# (12 GB) = ~48 GB per arm; the slot is deleted when the arm reaches STOP.
USED_GB=$( { du -s --block-size=1G "/data/user_data/$USER" 2>/dev/null || true; } | cut -f1)
echo "[rlx] arm=$ARM tag=$TAG stop=$STOP state_freq=$STATE_FREQ slots=$STATE_SLOTS fail=$FAIL reward=$REWARD user_data=${USED_GB}GB" >&2
# The guard applies to a fresh start only: a run resuming from its own slot needs no new space
# (round 2, 16:00: the guard counted A2's own 36 GB slot and refused to resume).
# STATE_SLOTS=2 (2026-11-07): alternate resume / resume.alt so a preemption during a write
# keeps the previous state (C2 lost its only slot at step 80); needs ~36 GB more.
if [ ! -f "$OUT/resume/trainer_state.json" ] && [ ! -f "$OUT/resume.alt/trainer_state.json" ] \
   && [ "${USED_GB:-999}" -gt ${GUARD_GB:-440} ]; then
  echo "[rlx] ABORT: ${USED_GB} GB used (> ${GUARD_GB:-440}), an arm needs ~48 GB" >&2; exit 3
fi

# round 3: arm D2/D3/D4 trains on the same rows with the "unknown" sentence in every prompt
TRAIN_FILE=$R/data/train.parquet
case $ARM in D2|D3|D4)
  TRAIN_FILE=$R/data/train_contract.parquet
  [ -f "$TRAIN_FILE" ] || python "$HOME/rlx/make_contract.py" "$R/data/train.parquet" "$TRAIN_FILE" ;;
esac

export VLLM_ATTENTION_BACKEND=XFORMERS RAY_TMPDIR=/tmp/ray_$SLURM_JOB_ID
cd "$HOME/rlx/Search-R1"
python -m verl.trainer.main_ppo \
  data.train_files="$TRAIN_FILE" data.val_files="$R/data/val.parquet" \
  data.train_data_num=null data.val_data_num=null \
  data.train_batch_size=$BATCH data.val_batch_size=64 \
  data.max_prompt_length=4096 data.max_response_length=500 data.max_start_length=2048 \
  data.max_obs_length=1000 data.shuffle_train_dataloader=True \
  algorithm.adv_estimator=grpo \
  actor_rollout_ref.model.path="$BASE" \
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
  trainer.project_name=rlx trainer.experiment_name="$TAG" \
  trainer.total_epochs=5 trainer.total_training_steps=$((STEPS + 1)) \
  trainer.default_local_dir="$OUT/seg_0" \
  max_turns=3 retriever.topk=3 \
  rlx.corpus_path="$R/data/corpus_train.json" rlx.val_corpus_path="$R/data/corpus_val.json" \
  rlx.fail_prob=$FAIL rlx.fail_seed=0 rlx.reward=$REWARD \
  rlx.resume_dir="$OUT/resume" rlx.state_freq=$STATE_FREQ rlx.state_slots=$STATE_SLOTS rlx.stop_step=$STOP rlx.data_seed=0
if [ -d "$OUT/seg_0/actor/global_step_$STOP" ] && [ "${KEEP_STATE:-0}" != 1 ]; then
  case "$OUT/resume" in /data/user_data/$USER/rlx/ckpt/*/resume) rm -rf "$OUT/resume" "$OUT/resume.alt"; echo "[rlx] deleted resume slots" >&2;; esac
fi
echo "[rlx] TRAIN DONE arm=$ARM tag=$TAG" >&2
