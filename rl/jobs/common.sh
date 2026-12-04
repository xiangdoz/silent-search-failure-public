# sourced by every rlx job; everything big lives in /data/user_data/$USER/rlx (own folder,
# never shared with another project's venv, cache or weights)
R=/data/user_data/$USER/rlx
export UV_CACHE_DIR=$R/.uv_cache UV_PYTHON_INSTALL_DIR=$R/.uv_python
export HF_HOME=$R/.hf_home HF_HUB_CACHE=$R/hf_hub HF_DATASETS_CACHE=$R/.hf_datasets
export PATH=$HOME/.local/bin:$PATH
export PYTHONPATH=$HOME/rlx/Search-R1:$HOME/rlx
export TOKENIZERS_PARALLELISM=true PYTHONUNBUFFERED=1
BASE_REPO=Qwen/Qwen2.5-3B-Instruct
mkdir -p "$R" "$HOME/logs/sbatch"
