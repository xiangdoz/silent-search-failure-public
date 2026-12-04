#!/usr/bin/env bash
# N screening across the six models, cheapest first (Alan 11/17: keep variants every model answers
# from the records). Each model runs N on the variants of POOL that every earlier model passed;
# run_pilot.py skips variants already in its output, so rerunning with a larger pool (or after a
# matcher change) runs only what is missing.
# Stops if a model's run has more than 10 error rows (errors would count as fails).
# Usage: bash pilot/monaco/screen_chain.sh POOL_JSONL [PREFIX] [extra run_pilot flags...]
# 11/18: PREFIX note + --search-note for the search-note prompt (Alan); Kimi through Fireworks (Sail rejected moonshotai/Kimi-K3 on 11/18).
# 11/20: GPT through the OpenAI API and Opus through the Anthropic API (the CMU gateway key is used up),
# as in experiments/run_broad_set.sh; only the OpenAI provider keeps OPENAI_API_KEY.
set -euo pipefail
cd "$(dirname "$0")/../.."
POOL=${1:-data/external/monaco_cf_pool.jsonl}
PFX=${2:-screen}
shift $(( $# > 2 ? 2 : $# ))
EXTRA=("$@")
runs=()
while read -r tag provider model pin pout workers; do
  out=runs/monaco_pilot/${PFX}_$tag.jsonl
  cand=data/external/${PFX}_cand_$tag.jsonl
  if [ ${#runs[@]} -eq 0 ]; then cp "$POOL" "$cand"
  else python -X utf8 pilot/monaco/screen.py "$POOL" "$cand" "${runs[@]}" | tail -1; fi
  echo "== $tag ($model): $(wc -l < "$cand") candidate variants"
  U="env -u OPENAI_API_KEY"; [ "$provider" = openai ] && U=env
  $U python -X utf8 pilot/monaco/run_pilot.py --provider "$provider" --model "$model" \
    --price-in "$pin" --price-out "$pout" --max-usd 25 --workers "$workers" \
    --tasks "$cand" --conditions N --out "$out" "${EXTRA[@]}" 2>&1 | grep -v "^  error" | tail -2
  err=$(grep -c '"error": "' "$out" || true)
  if [ "${err:-0}" -gt 10 ]; then echo "STOP: $tag has $err error rows"; exit 1; fi
  runs+=("$out")
done <<'EOF'
dsv4pro sail deepseek-ai/DeepSeek-V4-Pro-0813 1.32 3.96 10
glm sail zai-org/GLM-5.3 1.40 4.40 10
qwen fireworks accounts/fireworks/models/qwen3p8-max 2.00 6.00 8
gpt openai gpt-6.1-sol 2.00 10.00 6
kimi fireworks accounts/fireworks/models/kimi-k3 3.00 15.00 8
opus anthropic claude-opus-5-5 4.00 20.00 6
EOF
python -X utf8 pilot/monaco/screen.py "$POOL" data/external/${PFX}_after_all6.jsonl "${runs[@]}"
echo "CHAIN DONE"
