#!/bin/bash
#SBATCH --job-name=rlx-pin
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=1
#SBATCH --mem=2G
#SBATCH --time=0:10:00
#SBATCH --output=/home/%u/logs/sbatch/%j-%x-%N.out
#SBATCH --error=/home/%u/logs/sbatch/%j-%x-%N.err
# Make step KEEP the newest checkpoint of each arm in ARMS, so eval.sh (which takes the newest)
# evaluates it. Checkpoints after KEEP are moved (not deleted) to $R/ckpt/<arm>/parked/.
# Reason (2026-11-06): arm B collapsed under GRPO at steps ~127-140; all arms are compared at
# step 100, the last common checkpoint before any collapse (Search-R1 practice: last valid ckpt).
# Refuses to touch an arm whose KEEP checkpoint is missing.
set -euo pipefail
source "$HOME/rlx/jobs/common.sh"
KEEP=${KEEP:?set KEEP}
for ARM in ${ARMS:?set ARMS}; do
  python - "$R/ckpt/$ARM" "$KEEP" <<'EOF'
import os, re, sys
out, keep = sys.argv[1], int(sys.argv[2])
pat = re.compile(re.escape(out) + r"/seg_(\d+)/actor/global_step_(\d+)$")
found = []
for seg in sorted(os.listdir(out)):
    a = out + "/" + seg + "/actor"
    if os.path.isdir(a):
        for d in os.listdir(a):
            m = pat.match(a + "/" + d)
            if m:
                found.append((int(m.group(1)) + int(m.group(2)), a + "/" + d))
print(f"[pin] {out}: {sorted(found)}", file=sys.stderr)
if keep not in [s for s, _ in found]:
    sys.exit(f"[pin] ABORT {out}: no checkpoint at step {keep}")
park = out + "/parked"
os.makedirs(park, exist_ok=True)
for s, p in sorted(found):
    if s > keep:
        dst = park + f"/step_{s}_" + p.split("/")[-3]
        assert pat.match(p) and not os.path.exists(dst)
        os.rename(p, dst)
        print(f"[pin] parked {p} -> {dst}", file=sys.stderr)
print(f"[pin] {out}: newest is now step {keep}", file=sys.stderr)
EOF
done
echo "[pin] PIN DONE" >&2
