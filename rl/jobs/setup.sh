#!/bin/bash
#SBATCH --job-name=rlx-setup
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=16
#SBATCH --mem=64G
#SBATCH --time=3:00:00
#SBATCH --requeue
#SBATCH --output=/home/%u/logs/sbatch/%j-%x-%N.out
#SBATCH --error=/home/%u/logs/sbatch/%j-%x-%N.err
# Idempotent: venv (Search-R1's stack: torch 2.4, vLLM 0.6.3), HotpotQA data, base weights.
set -euo pipefail
source "$HOME/rlx/jobs/common.sh"
command -v uv >/dev/null || { echo "uv missing in ~/.local/bin"; exit 2; }
[ -x "$R/venv/bin/python" ] || uv venv --python 3.10 "$R/venv"
source "$R/venv/bin/activate"
if ! python -c "import vllm, flash_attn, tensordict, hydra, ray" 2>/dev/null; then
  uv pip install "torch==2.4.0" "vllm==0.6.3" "transformers==4.47.1" "tensordict==0.5.0" \
    "ray[default]==2.40.0" hydra-core codetiming datasets dill pandas pyarrow accelerate \
    pybind11 "numpy<2" huggingface_hub pytest
  uv pip install "https://github.com/Dao-AILab/flash-attention/releases/download/v2.6.3/flash_attn-2.6.3+cu123torch2.4cxx11abiFALSE-cp310-cp310-linux_x86_64.whl"
fi
uv pip install "setuptools<70"     # triton imports it at runtime; uv venvs do not ship it
uv pip install "pyarrow==17.0.0"   # pandas parquet I/O; datasets is not used (prep reads the JSON)
python - <<'EOF'
import torch, vllm, transformers, flash_attn, tensordict, ray
print("versions torch", torch.__version__, "vllm", vllm.__version__, "transformers",
      transformers.__version__, "flash_attn", flash_attn.__version__, "ray", ray.__version__)
from verl.trainer import main_ppo   # the patched Search-R1 imports cleanly
from search_r1.llm_agent import generation
print("search-r1 import ok")
EOF
uv pip freeze > "$HOME/rlx/env.lock.txt"
(cd "$HOME/rlx" && python -m pytest -q tests)
[ -f "$R/data/train.parquet" ] || python "$HOME/rlx/prep_hotpot.py" --out "$R/data"
python - <<EOF
from huggingface_hub import snapshot_download
p = snapshot_download("$BASE_REPO")
print("weights", p)
EOF
du -sh "$R"/* 2>/dev/null
echo SETUP DONE
