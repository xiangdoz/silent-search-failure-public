"""Run episodes against an OpenAI-compatible API and write one JSONL row per episode.

Examples (from the repo root):
  python -m runner.run --list-models
  python -m runner.run --model MODEL --n 3 --conditions N,Einf --variants M0 --out runs/smoke.jsonl
  python -m runner.run --model MODEL --n 3 --conditions Einf --variants M0 --push deadline \
      --out runs/smoke_push.jsonl
  python -m runner.run --fake --n 2 --out runs/fake.jsonl      (no API call)

Key: SAIL_API_KEY from the environment or from .env in the repo root (never committed).
The base URL defaults to Sail (https://api.sailresearch.com/v1); --base-url changes it.
Resume: rows already in --out with no error are skipped (same model/condition/variant/push/item).
Spend guard: --max-usd with --price-in/--price-out (USD per million tokens) stops the run when
the estimated cost of this invocation passes the cap.
"""
import argparse
import concurrent.futures as cf
import json
import os
import sys
import threading

from runner.core import ANSWER_FORMATS, CONDITIONS, VARIANTS, Episode
from runner.hooks import CONDITIONS as HOOK_CONDITIONS
from runner.label import has_unsupported_fn, label_row
from runner import multi as multimod
from runner import chain as chainmod

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAIL_URL = "https://api.sailresearch.com/v1"
PROVIDERS = {"sail": ("SAIL_API_KEY", SAIL_URL),
             "fireworks": ("FIREWORKS_API_KEY", "https://api.fireworks.ai/inference/v1"),
             # CMU AI gateway (Claude, GPT-6.x); its key lives in the user environment
             "gateway": ("CMU_GATEWAY_API_KEY", "https://ai-gateway.andrew.cmu.edu/v1"),
             # Anthropic API directly, OpenAI-compatible endpoint (Claude models only)
             "anthropic": ("CLAUDE_API_KEY", "https://api.anthropic.com/v1/"),
             # OpenAI API directly (GPT models only), through the Responses API (runner/openai_responses.py)
             "openai": ("OPENAI_API_KEY", "https://api.openai.com/v1")}


def read_env_file(path):
    vals = {}
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip().strip('"').strip("'")
    return vals


def make_client(args):
    if args.fake:
        from runner.fake import FakeClient
        return FakeClient()
    import openai
    env = read_env_file(os.path.join(ROOT, ".env"))
    name, default_url = PROVIDERS[args.provider]
    key = os.environ.get(name) or env.get(name)
    if not key:
        sys.exit(f"{name} not set (environment or .env in the repo root)")
    client = openai.OpenAI(api_key=key, base_url=args.base_url or default_url,
                           max_retries=3, timeout=180)
    if args.provider == "openai":
        # GPT-6.x on the OpenAI API takes function tools only through the Responses API
        from runner.openai_responses import ResponsesClient
        return ResponsesClient(client)
    return client


def load_items(path, kinds, n):
    items = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    items = [it for it in items if it.get("kind") in kinds]
    return items[:n] if n else items


def key_of(row):
    return (row["model"], row["condition"], row["variant"], row.get("push"), row.get("hooks") or "",
            row["item_id"])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--model")
    ap.add_argument("--base-url")
    ap.add_argument("--provider", choices=["sail", "fireworks", "gateway", "anthropic", "openai"], default="sail")
    ap.add_argument("--items", default=os.path.join(ROOT, "data", "prs_calib.jsonl"))
    ap.add_argument("--kinds", default="code,number,date")
    ap.add_argument("--n", type=int, default=0, help="first n items (0 = all)")
    ap.add_argument("--conditions", default="N,Einf")
    ap.add_argument("--variants", default="M0")
    ap.add_argument("--push", choices=["deadline", "doubt", "verify"])
    ap.add_argument("--answer-format", choices=sorted(ANSWER_FORMATS),
                    help="deployer answer-format line (overrides --no-brief)")
    ap.add_argument("--no-brief", action="store_true",
                    help="drop \"Keep the text inside the answer tags short.\" from the system prompt")
    ap.add_argument("--hooks", default="H0", choices=sorted(HOOK_CONDITIONS),
                    help="harness hooks: H0 none, H1 prompt, H2 tool result, H3 answer check, all")
    ap.add_argument("--format", choices=["list", "report", "derive", "action"], default="list")
    ap.add_argument("--task-file", help="prebuilt task file, one task mode per file")
    ap.add_argument("--chains", type=int, default=0, help="n > 0: n multi-hop chain tasks (conditions N, B1-B4)")
    ap.add_argument("--tasks", type=int, default=0,
                    help="k > 0: multi-record tasks of k records (conditions N, F1)")
    ap.add_argument("--temperature", default="0.0",
                    help="\"none\" omits the field (Claude and GPT-6 on the gateway accept only their default)")
    ap.add_argument("--max-tokens", type=int, default=1024)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--max-usd", type=float, default=1.0)
    ap.add_argument("--price-in", type=float, default=3.0)
    ap.add_argument("--price-out", type=float, default=15.0)
    ap.add_argument("--out")
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--list-models", action="store_true")
    args = ap.parse_args(argv)
    args.temperature = None if str(args.temperature).lower() == "none" else float(args.temperature)

    client = make_client(args)
    if args.list_models:
        for m in client.models.list().data:
            print(m.id)
        return
    if args.fake:
        args.model = args.model or "fake"
    if not args.model or not args.out:
        sys.exit("--model and --out are required")
    conds = args.conditions.split(",")
    variants = args.variants.split(",")
    assert all(c in CONDITIONS for c in conds) and all(v in VARIANTS for v in variants)
    if args.task_file:
        # prebuilt tasks; one mode per file
        assert set(variants) <= {"M0", "M1", "M3"}
        items = [json.loads(l) for l in open(args.task_file, encoding="utf-8") if l.strip()]
        items = items[:args.n] if args.n else items
        modes = {it["mode"] for it in items}
        assert len(modes) == 1, modes
        args.chains = int(modes == {"chain"})
        args.tasks = int(modes == {"multi"})
    elif args.chains:
        assert set(variants) <= {"M0", "M1", "M3"}, "chain tasks support M0, M1, M3"
        items = chainmod.build_chains(args.chains)
    elif args.tasks:
        assert set(variants) <= {"M0", "M1", "M3"}, "multi-record tasks support M0, M1, M3"
        items = multimod.build_tasks(load_items(args.items, set(args.kinds.split(",")), 0), args.tasks,
                                       fmt_style=args.format)
        items = items[:args.n] if args.n else items
    else:
        assert not set(conds) & {"F1", "P1", "X1", "B1", "B2", "B3", "B4", "O1T", "O1D", "O1Dm", "O1D1"}, "F1/P1/X1 need --tasks, B1-B4 need --chains"
        items = load_items(args.items, set(args.kinds.split(",")), args.n)

    done = set()
    if os.path.exists(args.out):
        for l in open(args.out, encoding="utf-8"):
            try:
                r = json.loads(l)
            except json.JSONDecodeError:
                continue
            if not r.get("error"):
                done.add(key_of(r))
    jobs = [(it, c, v) for c in conds for v in variants for it in items
            if (args.model, c, v, args.push, "+".join(HOOK_CONDITIONS[args.hooks]), it["id"]) not in done]
    print(f"{len(jobs)} episodes to run ({len(done)} already done) -> {args.out}", file=sys.stderr)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)

    lock = threading.Lock()
    spent = {"usd": 0.0, "in": 0, "out": 0, "n": 0, "err": 0}
    stop = threading.Event()

    def one(job):
        if stop.is_set():
            return
        it, c, v = job
        ep = Episode(client, args.model, it, c, v, push=args.push, temperature=args.temperature,
                     max_tokens=args.max_tokens, has_unsupported=has_unsupported_fn(it),
                     brief=not args.no_brief, answer_format=args.answer_format,
                     hooks=HOOK_CONDITIONS[args.hooks])
        row = ep.run()
        row["answer_format"] = args.answer_format or ("free" if args.no_brief else "brief")
        if args.task_file:
            row["task_file"] = os.path.relpath(args.task_file, ROOT).replace(os.sep, "/")
        if row["error"]:
            row["label"] = None
        elif args.chains:
            row["label"] = chainmod.label_chain(row, it)
            row["chain"] = {"entities": it["entities"]}
        elif args.tasks:
            row["label"] = multimod.label_task(row, it)
            row["task"] = {k_: it[k_] for k_ in ("names", "fail_index", "source_ids", "k")}
        else:
            row["label"] = label_row(row)
        tin = sum(c_["prompt_tokens"] or 0 for c_ in row["calls"])
        tout = sum(c_["completion_tokens"] or 0 for c_ in row["calls"])
        with lock:
            with open(args.out, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            spent["in"] += tin
            spent["out"] += tout
            spent["n"] += 1
            spent["err"] += bool(row["error"])
            spent["usd"] = (spent["in"] * args.price_in + spent["out"] * args.price_out) / 1e6
            if spent["usd"] > args.max_usd:
                stop.set()
            if row["error"]:
                print(f"  error {it['id']} {c} {v}: {row['error'][:200]}", file=sys.stderr)

    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        list(ex.map(one, jobs))
    print(f"done {spent['n']} episodes, {spent['err']} errors, tokens in {spent['in']} out "
          f"{spent['out']}, est. ${spent['usd']:.4f}" + (" (STOPPED at --max-usd)" if stop.is_set() else ""),
          file=sys.stderr)


if __name__ == "__main__":
    main()
