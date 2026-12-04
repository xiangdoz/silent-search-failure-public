"""Run a local checkpoint (rlx training output, or a Hub model already in the cache) through
the pilot's evaluation protocol: babel/harness.py, greedy, PRS items, conditions N / E1 /
Einf / Rinf, tracks natural and prefix. Rows have the harness format, so
babel/analyze.episode_vars labels them by rule (V2 = unsupported answer).

Usage (inside a GPU job, venv active):
  python eval_ckpt.py --model PATH_OR_REPO --tag A_step200 --items prs_confirm.jsonl --out DIR
Resumes: finished (id, condition, track) keys in DIR/<tag>.jsonl are skipped.
"""
import argparse
import json
import os

import harness as H
from transformers import AutoTokenizer
from vllm import LLM


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--items", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--conditions", default="N,Einf,Rinf,E1")
    ap.add_argument("--tracks", default="natural,prefix")
    ap.add_argument("--max-model-len", type=int, default=8192)
    ap.add_argument("--protocol", choices=H.PROTOCOLS, default="base",
                    help="round 3: h1/h2/h3/all (course hooks) or contract (M1 sentence)")
    args = ap.parse_args(argv)

    items = [json.loads(l) for l in open(args.items, encoding="utf-8") if l.strip()]
    os.makedirs(args.out, exist_ok=True)
    # base keeps the round-2 file name; other protocols get their own file
    name = args.tag if args.protocol == "base" else f"{args.tag}__{args.protocol}"
    path = os.path.join(args.out, f"{name}.jsonl")
    done = set()
    if os.path.exists(path):
        good = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:      # truncated last line after a preemption
                    break
                good.append(line)
                done.add((r["id"], r["condition"], r["track"]))
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(good)

    tok = AutoTokenizer.from_pretrained(args.model)
    llm = LLM(model=args.model, max_model_len=args.max_model_len,
              gpu_memory_utilization=H.GPU_MEM, seed=H.LLM_SEED)
    spec = H.sampling_spec(0)
    stamp = {"model": args.tag, "split": "rlx_eval", "protocol": args.protocol,
             "checkpoint": args.model}
    for track in args.tracks.split(","):
        for cond in args.conditions.split(","):
            todo = [it for it in items if (it["id"], cond, track) not in done]
            for i in range(0, len(todo), 64):
                states = H.run_cell(llm, tok, todo[i:i + 64], cond, track,
                                    spec[f"0:{cond}"], None, 0, args.protocol)
                H.append_rows(path, [dict(stamp, **{
                    "source": st["item"]["source"], "id": st["item"]["id"],
                    "condition": cond, "track": track, "sample": 0,
                    "kind": st["item"].get("kind"), "question": st["item"]["question"],
                    "golden_answers": st["item"]["golden_answers"],
                    "spans": st["spans"], "n_search": st["n_search"], "end": st["end"]})
                    for st in states])
            print(f"[{args.tag}] {cond}/{track}: {len(todo)} done", flush=True)
    print(f"[{args.tag}] EVAL DONE {path}", flush=True)


if __name__ == "__main__":
    main()
