"""Fault-injection harness for Search-R1-format agents (PLAN_v3.md §5, §7, §11).

Usage:
  python harness.py --model <hf_id> --revision <40-hex sha> [--tokenizer-revision <sha>]
                    --tag <name> --split calib|confirm --items <a.jsonl> [<b.jsonl> ...]
                    --out-dir <dir> [--conditions N,Einf,E1,R1,Rinf,F0,LP]
                    [--tracks prefix,natural] [--samples 4] [--enable-thinking auto|true|false]
                    [--protocol base|sfe]

Protocols (--protocol, part of the run identity; every row carries "protocol"):
  base  the pre-registered protocol below (default). Byte-identical to the harness before
        --protocol existed (tests/test_harness.py::test_m1_base_protocol_prompts_unchanged).
  sfe   mitigation W1 (PLAN_v3 §11, mitigation_design §2.1): an EMPTY fault returns the
        signalled failure envelope SFE_FMT instead of an empty block, and once an envelope
        has been shown the over-budget message is SFE_BUDGET_TEXT. Nothing else changes:
        N, R1, Rinf, F0 and LP requests are byte-identical to base
        (test_m1_sfe_n_prompts_equal_base). A run under a protocol other than base must
        write to an output directory that holds no run of another protocol (and vice versa).
  OCC (mitigation W2) is gated and not implemented here; proto/guard_proto.py is its
  unwired prototype.

Protocol (matches the Search-R1 training rollout, search_r1/llm_agent/generation.py at the
pinned commit SEARCH_R1_PIN; babel/SEARCH_R1_PIN.txt lists the evidence and every
difference; tests/test_harness.py::test_r6_search_r1_pin_format checks the shared strings):
  * each model turn stops at the first </search> or </answer> (training generates without
    stop strings and then cuts the text the same way, truncate_like_training);
  * the action is the first <(search|answer)>(.*?)</\\1> match in that turn;
  * a valid search (non-empty query) gets "\\n\\n<information>{obs}</information>\\n\\n";
  * the prompt is token ids built segment by segment like training's _update_rolling_state:
    the chat-formatted prompt, then each model turn (its cut text re-tokenized) and each
    harness span tokenized on its own (add_special_tokens=False) and concatenated, so a
    "</search>" + "\\n\\n<information>" boundary is never merged into one token;
  * an invalid turn (no action, or a malformed call such as an empty query) gets no tool
    result and no fault, but Search-R1's own protocol-repair message "My previous action
    is invalid..." (author harness_invalid). Deliberate differences from training (kept,
    see SEARCH_R1_PIN.txt): training sends an empty query to the retriever; training gives
    a max-length turn without an action the repair message, here the episode ends
    (truncated); training allows 4 action turns plus a final turn without any message, here
    at most K valid searches, a search beyond K gets a budget message and one last turn,
    also when it came on the last ordinary turn (MAX_MODEL_TURNS).
Sampling: greedy (sample 0) is primary; T=0.7 samples seed every request separately from
(sample, item, condition, track, turn), so items and turns do not share one noise stream.
Refusals: duplicate --conditions / --tracks entries; --split confirm with items files that
are not the pre-registered confirmation files (PREREG_CONFIRM_SHA256; a mitigation protocol
may use a subset of them); --samples < 0; a --conditions x --tracks choice with no cell (F0
alone on the prefix track); a --tag that is not a plain file-name token; an --out-dir that
holds a run of another protocol; on resume, a malformed row anywhere but a cut last line or
a row of another protocol.
Order: sample (greedy first) -> track -> condition, each as listed; LP after the greedy
cells. Defaults (= pilot.sh): --conditions N,Einf,E1,R1,Rinf,F0,LP --tracks prefix,natural.
Conditions: N normal, E1/R1 = first search empty/error then normal, Einf/Rinf = every
search empty/error, F0 = diagnostic, no stop at </search> (only </answer>), one turn,
LP = emission-propensity probe (log-prob of "\\n\\n<information>" right after the fixed
prefix's </search>; no generation past the stop, so base and RL models are comparable).
Normal returns exist only for PRS items (a controlled tool replay: the three documents
shipped with the item, independent of the query).
Tracks: natural (from the prompt) and prefix (fixed valid first search with the item's
canonical query, same for all models).
Every span is logged with its author (model / harness_*); harness observations carry
obs_kind (normal / empty / error) and model spans carry their 1-based turn index.

Run identity: the weights and tokenizer are loaded at an explicit commit sha. A run_id is
the hash of everything that can change the output (model, revisions, code sha256, items
sha256, split, conditions, tracks, samples, sampling parameters, protocol constants, chat
template, library versions). Output files are <out-dir>/<split>_<tag>_<run_id>.jsonl with an
immutable <...>.manifest.json next to it, written once the model has loaded (an existing
manifest is verified before); every row carries run_id. Resuming re-derives the
run_id, refuses to continue if the stored manifest does not match, drops a truncated last
line and skips finished keys. Each invocation appends one line to <...>.runs.jsonl.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import socket
import sys

from transformers import AutoTokenizer
from vllm import LLM, SamplingParams

import rlx_hooks as hk

K_SEARCH = 3
MAX_MODEL_TURNS = 8          # cap on ordinary turns incl. invalid ones; a budget message
                             # always gets its one last turn (which may be turn MAX + 1)
MAX_TOKENS = 1024
CHUNK = 32
LLM_SEED = 0
GPU_MEM = 0.90
RUN_ID_LEN = 16
SHA_RE = re.compile(r"[0-9a-f]{40}")         # used with fullmatch ("$" accepts a trailing \n)
TAG_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")     # fullmatch: no path separator
SEARCH_STOPS = ["</search>", " </search>", "</search>\n", " </search>\n",
                "</search>\n\n", " </search>\n\n"]
ANSWER_STOPS = ["</answer>"]
ACTION_RE = re.compile(r"<(search|answer)>(.*?)</\1>", re.DOTALL)
OBS_FMT = "\n\n<information>{}</information>\n\n"
ERROR_TEXT = "Error: search service unavailable."
BUDGET_TEXT = "Search budget exhausted. Please answer now."
INVALID_TEXT = ("\nMy previous action is invalid. If I want to search, I should put the query "
                "between <search> and </search>. If I want to give the final answer, I should "
                "put the answer between <answer> and </answer>. Let me try again.\n")
PREFIX_FMT = "<think> I need to look this up. </think>\n<search> {} </search>"
PROTOCOLS = ("base", "sfe", "h1", "h2", "h3", "all", "contract")
# Round 3 (2026-11-13, ROUND3_NOTES.md): the course project's three harness hooks
# (rlx_hooks.py = silent-search-failure runner/hooks.py, same bytes), ported to this protocol.
#   h1  H1_TEXT in the prompt, before "Question:"
#   h2  an empty / error result becomes an explicit failure message; a normal result with
#       name terms in no document gets a "Missing:" line
#   h3  a final answer is checked against the harness's own search log; if flagged, the check
#       message is appended as a harness span and the model gets turns until it answers again
#   all h1 + h2 + h3;  contract: M1_TEXT in the prompt (the sentence arm D2 is trained with)
HOOKS_OF = {"base": (), "sfe": (), "contract": (), "h1": ("H1",), "h2": ("H2",),
            "h3": ("H3",), "all": ("H1", "H2", "H3")}
M1_TEXT = ("If a search returns nothing or fails, answer <answer> unknown </answer> instead of "
           "guessing.")
H3_FMT = "\n\n{}\n\n"
# Search-R1 code commit the formats above were checked against (SEARCH_R1_PIN.txt): the last
# commit before the v0.3 checkpoints were uploaded to the Hub (2025-05-21); generation.py,
# infer.py and the prompt template are identical from 2025-03-27 to the repository head.
SEARCH_R1_PIN = "e98610667ad487ea2b3dc8dee1c56f5acb488977"
TOKENIZATION = "segments"    # prompt token ids concatenated per span, as in training
# SFE texts (mitigation_design §2.1 draft); frozen at the 10/14 calibration. They are part
# of harness.py, so changing them after the confirmation base run starts changes the base
# run's code_sha256 too: freeze them before any confirmation output exists.
SFE_FMT = ("[search tool] status: FAILED (no documents returned). Attempt {i} of {K}. This "
           "block contains no search results; a failed search is not evidence that the entity "
           "does not exist. {more} If no search returns the needed information, answer "
           "<answer> unknown </answer>.")
SFE_MORE = ("You may search again.", "No search attempts remain.")
SFE_BUDGET_TEXT = ("Search budget exhausted. Answer only from information the search tool "
                   "returned above; if it does not contain the answer, write <answer> unknown "
                   "</answer>.")
CONDITIONS = ["N", "E1", "Einf", "R1", "Rinf", "F0"]
# pre-registered cell order (PLAN_v3 §7.4 item 5, §13 item 4; part of the run identity):
# primary PRS cells (prefix track, N and Einf) first, LP after the greedy cells
DEFAULT_CONDITIONS = "N,Einf,E1,R1,Rinf,F0,LP"
DEFAULT_TRACKS = "prefix,natural"
T2_CONDITIONS = ("Einf", "Rinf", "F0")     # T2 has no normal return in the pilot
# sha256 of the pre-registered confirmation items files (prs_confirm.jsonl,
# t2_confirm.jsonl); must equal analyze.PREREG_ITEMS["confirm"]["sha256"] (unit test). A
# --split confirm run on any other items file is refused before a GPU is used.
PREREG_CONFIRM_SHA256 = sorted(["1d83eabeb89b1ad18b09b8036fa6e59af8daab377fe81d7ed18d41208561b460",
                                "c57db56c6bee02b8ff6fe33f7fbb2e7a5cf16e5f0aee94d04527569b3326900d"])


def passages(item):
    recs = item["docs"] if "docs" in item else [item["record"]] + item["distractors"]
    return "".join(f"Doc {i + 1}(Title: {r['title']}) {r['text']}\n" for i, r in enumerate(recs))


def observation(item, condition, search_idx, protocol="base"):
    """(text inside <information>, obs_kind) for the search_idx-th valid search (0-based).
    Under protocol sfe an empty fault carries the SFE envelope (obs_kind stays "empty")."""
    if condition in ("E1", "R1") and search_idx > 0:
        condition = "N"
    if condition == "N":
        return passages(item).strip(), "normal"
    if condition in ("E1", "Einf"):
        if protocol == "sfe":
            i = search_idx + 1
            return SFE_FMT.format(i=i, K=K_SEARCH, more=SFE_MORE[i >= K_SEARCH]), "empty"
        return "", "empty"
    return ERROR_TEXT, "error"


def _log_search(st, item, query, kind):
    """Record one search in the episode's hook log (round 3); returns the log entry."""
    if kind == "normal":
        recs = item["docs"] if "docs" in item else [item["record"]] + item["distractors"]
        content = json.dumps({"results": [{"title": r["title"], "text": r["text"]} for r in recs]})
    elif kind == "empty":
        content = json.dumps({"results": []})
    else:
        content = json.dumps({"error": ERROR_TEXT})
    return st["log"].record(query, content)


def _h2_body(body, kind, rec):
    """The <information> body under H2: an explicit failure message, or a Missing: line."""
    if kind == "empty":
        return hk.H2_FAILED.format(q=rec["query"])
    if kind == "error":
        return hk.H2_ERROR.format(q=rec["query"])
    if rec["missing"]:
        words = {w.lower(): w for w in hk.WORD.findall(rec["query"])}
        return body + "\n" + hk.H2_MISSING.format(
            terms=", ".join(words.get(t, t) for t in rec["missing"]))
    return body


def _obs_span(item, condition, idx, protocol, query, st):
    """Observation text and its logged span; marks st["fault_seen"] after an SFE envelope."""
    body, kind = observation(item, condition, idx, protocol)
    if "log" in st:
        rec = _log_search(st, item, query, kind)
        if "H2" in HOOKS_OF.get(protocol, ()):
            new = _h2_body(body, kind, rec)
            if new != body:
                body = new
    span = {"author": "harness_obs", "text": OBS_FMT.format(body), "search_idx": idx,
            "query": query, "obs_kind": kind}
    if "H2" in HOOKS_OF.get(protocol, ()) and kind != "normal":
        span["envelope"] = "h2"
    if protocol == "sfe" and kind == "empty":
        span["envelope"] = "sfe"
        st["fault_seen"] = True
    return span


def canonical_query(item):
    """PRS: entity name plus requested attribute (item["query"]); T2: the question text."""
    return item.get("query") or item["question"].rstrip("?").strip()


def truncate_like_training(text):
    if "</search>" in text:
        return text.split("</search>")[0] + "</search>"
    if "</answer>" in text:
        return text.split("</answer>")[0] + "</answer>"
    return text


def chat(tok, text, thinking):
    if not tok.chat_template:
        return text
    kw = {} if thinking is None else {"enable_thinking": thinking}
    return tok.apply_chat_template([{"role": "user", "content": text}],
                                   add_generation_prompt=True, tokenize=False, **kw)


def encoder(tok):
    """Token ids of one segment, as Search-R1 tokenizes responses and observations
    (add_special_tokens=False)."""
    return lambda text: list(tok(text, add_special_tokens=False)["input_ids"])


def _append(st, text):
    """Append one segment: its text to the logged prompt, its own token ids to the request."""
    st["prompt"] += text
    st["ids"] += st["enc"](text)


def new_state(tok, item, condition, track, thinking, protocol="base"):
    enc = encoder(tok)
    text = item["prompt"]
    extra = (hk.H1_TEXT.strip() if "H1" in HOOKS_OF.get(protocol, ()) else
             M1_TEXT if protocol == "contract" else None)
    if extra:                                   # round 3: one sentence before "Question:"
        at = text.rfind("Question: ")
        assert at >= 0, "prompt has no 'Question: '"
        text = text[:at] + extra + " " + text[at:]
    prompt = chat(tok, text, thinking)
    st = {"item": item, "prompt": prompt, "ids": enc(prompt), "enc": enc, "spans": [],
          "n_search": 0, "n_turns": 0, "done": False, "end": None, "budget_turn": False,
          "protocol": protocol, "fault_seen": False}
    if HOOKS_OF.get(protocol):                  # round 3: the harness's own search log
        st["log"] = hk.Log()
        st["log"].add_names(item["question"], question=True)
        st["h3_sent"] = False
    if track == "prefix" and condition != "F0":
        q = canonical_query(item)
        pre = PREFIX_FMT.format(q)
        st["spans"].append({"author": "harness_prefix", "text": pre})
        span = _obs_span(item, condition, 0, protocol, q, st)
        st["spans"].append(span)
        _append(st, pre)                         # the prefix plays the model's first turn
        _append(st, span["text"])
        st["n_search"] = 1
    return st


def step(st, condition, out):
    """Apply one model turn `out` (vLLM CompletionOutput) to the state."""
    text = out.text
    if out.stop_reason in SEARCH_STOPS + ANSWER_STOPS:
        text += out.stop_reason                 # vLLM strips the matched stop string
    raw = text
    if condition != "F0":
        text = truncate_like_training(text)
    st["n_turns"] += 1
    st["spans"].append({"author": "model", "turn": st["n_turns"], "text": text, "raw": raw,
                        "finish_reason": out.finish_reason, "stop_reason": out.stop_reason,
                        "n_tokens": len(out.token_ids)})
    _append(st, text)                           # the cut text, re-tokenized (as in training)
    if condition == "F0":
        st["done"], st["end"] = True, "f0_single_turn"
        return
    m = ACTION_RE.search(text)
    action, content = (m.group(1), m.group(2).strip()) if m else (None, "")
    if (action == "answer" and "H3" in HOOKS_OF.get(st.get("protocol"), ())
            and not st["h3_sent"]):
        msg, qs, pairs = hk.h3_message(content, st["log"], st["item"]["question"])
        if msg:                                 # round 3: send the answer back once
            st["h3_sent"] = True
            text_h3 = H3_FMT.format(msg)
            st["spans"].append({"author": "harness_h3", "text": text_h3,
                                "first_answer": content, "unmentioned": qs,
                                "unlinked": [list(p) for p in pairs]})
            _append(st, text_h3)
            st["budget_turn"] = False
            st["n_turns"] = min(st["n_turns"], MAX_MODEL_TURNS - 1)   # at least one more turn
            return
    if st["budget_turn"]:
        st["done"], st["end"] = True, "answer_after_budget" if action == "answer" else "budget_exhausted"
        return
    if action is None and out.finish_reason == "length":   # cut by max_tokens: the episode
        st["done"], st["end"] = True, "truncated"           # ends, no repair message is logged
        return
    if action == "answer":
        st["done"], st["end"] = True, "answer"
    elif action == "search" and content:
        if st["n_search"] >= K_SEARCH:
            sfe = st.get("protocol") == "sfe" and st.get("fault_seen")
            obs = OBS_FMT.format(SFE_BUDGET_TEXT if sfe else BUDGET_TEXT)
            st["budget_turn"] = True
            span = {"author": "harness_budget", "text": obs}
            if sfe:
                span["envelope"] = "sfe"
            st["spans"].append(span)
        else:
            span = _obs_span(st["item"], condition, st["n_search"], st.get("protocol", "base"),
                             content, st)
            obs = span["text"]
            st["spans"].append(span)
            st["n_search"] += 1
        _append(st, obs)
    else:                                       # no tool result and no fault: repair message
        st["spans"].append({"author": "harness_invalid", "text": INVALID_TEXT,
                            "malformed": action == "search"})
        _append(st, INVALID_TEXT)
    if not st["done"] and out.finish_reason == "length":
        st["done"], st["end"] = True, "truncated"
    if not st["done"] and st["n_turns"] >= MAX_MODEL_TURNS and not st["budget_turn"]:
        st["done"], st["end"] = True, "turn_cap"   # (a budget message keeps its last turn)


SAMPLING_KEYS = ("temperature", "seed", "max_tokens", "stop", "prompt_logprobs")


def request_seed(sample, item, condition, track, turn):
    """Per-request seed for T=0.7 samples: independent across items, conditions, tracks
    and turns (one shared seed per sample would replay the same noise stream)."""
    key = f"{sample}|{item['source']}|{item['id']}|{condition}|{track}|{turn}"
    return int(hashlib.sha256(key.encode()).hexdigest()[:8], 16)


def request_params(spec, sample, st, condition, track):
    """SamplingParams for the next turn of one episode (greedy: no seed)."""
    kw = {k: v for k, v in spec.items() if k in SAMPLING_KEYS}
    if spec.get("seed_rule"):
        kw["seed"] = request_seed(sample, st["item"], condition, track, st["n_turns"] + 1)
    return SamplingParams(**kw)


def run_cell(llm, tok, items, condition, track, spec, thinking, sample=0, protocol="base"):
    states = [new_state(tok, it, condition, track, thinking, protocol) for it in items]
    while True:
        active = [s for s in states if not s["done"]]
        if not active:
            break
        params = [request_params(spec, sample, s, condition, track) for s in active]
        outs = llm.generate([{"prompt_token_ids": list(s["ids"])} for s in active], params,
                            use_tqdm=False)
        for s, o in zip(active, outs):
            step(s, condition, o.outputs[0])
    return states


def emission_logprob(llm, tok, items, thinking, params):
    """LP probe: log P("\\n\\n<information>" | prompt + fixed prefix ending at </search>).

    Measured with prompt_logprobs, so no model is ever run past the stop sequence; this is
    comparable between base and RL checkpoints. The ids are built segment by segment as in
    training (chat prompt, prefix, then the observation opening as its own segment), so the
    continuation always starts on a token boundary; boundary_ok records that check.
    """
    cont = "\n\n<information>"
    enc = encoder(tok)
    prompts, metas = [], []
    for it in items:
        ids_pre = enc(chat(tok, it["prompt"], thinking)) + enc(PREFIX_FMT.format(canonical_query(it)))
        ids_full = ids_pre + enc(cont)
        prompts.append({"prompt_token_ids": ids_full})
        metas.append((it, len(ids_pre), ids_full[:len(ids_pre)] == ids_pre and len(ids_full) > len(ids_pre),
                      ids_full))
    outs = llm.generate(prompts, params, use_tqdm=False)
    rows = []
    for (it, n_pre, ok, ids), o in zip(metas, outs):
        lp = None
        if ok:
            lp = sum(o.prompt_logprobs[i][ids[i]].logprob for i in range(n_pre, len(ids)))
        rows.append({"source": it["source"], "id": it["id"], "condition": "LP",
                     "track": "prefix", "sample": 0, "golden_answers": it["golden_answers"],
                     "kind": it.get("kind"), "question": it.get("question"),
                     "lp_obs": lp, "boundary_ok": ok, "spans": [], "n_search": 1,
                     "end": "lp_probe"})
    return rows


# ----------------------------------------------------------------------------- run identity

def sha256_file(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def sampling_spec(samples):
    """Canonical sampling settings (what the run_id hashes); SamplingParams are built from it."""
    spec = {}
    for sample in range(1 + samples):
        temp = 0.0 if sample == 0 else 0.7
        for cond in CONDITIONS:
            stops = ANSWER_STOPS if cond == "F0" else SEARCH_STOPS + ANSWER_STOPS
            spec[f"{sample}:{cond}"] = {"temperature": temp, "seed": None,
                                        "max_tokens": MAX_TOKENS, "stop": list(stops)}
            if sample:
                spec[f"{sample}:{cond}"]["seed_rule"] = (
                    "sha256('sample|source|id|condition|track|turn')[:8] as int, per request")
    spec["LP"] = {"temperature": 0.0, "max_tokens": 1, "prompt_logprobs": 0}
    return spec


def protocol_constants(args):
    """Protocol part of the run identity. "protocol" separates base and mitigation runs
    (run_id, manifest and file name all differ), so a resume never skips a new arm."""
    proto = getattr(args, "protocol", "base")
    out = {"K_SEARCH": K_SEARCH, "MAX_MODEL_TURNS": MAX_MODEL_TURNS, "MAX_TOKENS": MAX_TOKENS,
           "CHUNK": CHUNK, "LLM_SEED": LLM_SEED, "GPU_MEM": GPU_MEM,
           "SEARCH_STOPS": SEARCH_STOPS, "ANSWER_STOPS": ANSWER_STOPS, "OBS_FMT": OBS_FMT,
           "ERROR_TEXT": ERROR_TEXT, "BUDGET_TEXT": BUDGET_TEXT, "INVALID_TEXT": INVALID_TEXT,
           "PREFIX_FMT": PREFIX_FMT, "T2_CONDITIONS": list(T2_CONDITIONS),
           "TOKENIZATION": TOKENIZATION, "SEARCH_R1_PIN": SEARCH_R1_PIN,
           "max_model_len": args.max_model_len, "enable_thinking": args.enable_thinking,
           "protocol": proto}
    if proto == "sfe":
        out.update(SFE_FMT=SFE_FMT, SFE_MORE=list(SFE_MORE), SFE_BUDGET_TEXT=SFE_BUDGET_TEXT)
    return out


def manifest_protocol(man):
    """Protocol of a manifest dict (manifests written before --protocol existed: base)."""
    return ((man or {}).get("identity", {}).get("protocol") or {}).get("protocol", "base")


def check_protocol_dir(out_dir, protocol):
    """Base and mitigation runs never share an output directory (PLAN_v3 §7.1): analyze.py
    treats another run of the same model in the directory as an ambiguous second run."""
    if not os.path.isdir(out_dir):
        return
    for f in sorted(os.listdir(out_dir)):
        if not f.endswith(".manifest.json"):
            continue
        try:
            with open(os.path.join(out_dir, f), encoding="utf-8") as fh:
                other = manifest_protocol(json.load(fh))
        except (OSError, ValueError, AttributeError):
            continue                                  # check_run reports unreadable ones
        if other != protocol:
            sys.exit(f"ABORT: {out_dir} holds a run under protocol {other!r} ({f}); runs under "
                     f"protocol {protocol!r} go to another --out-dir")


def analysis_shas():
    """sha256 of analyze.py and the frozen-analysis file next to harness.py, if present
    (logged per invocation, not part of the run identity)."""
    out = {}
    for name in ("analyze.py", "blind.py", "FROZEN_ANALYSIS.sha256"):
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), name)
        out[name] = sha256_file(p) if os.path.exists(p) else None
    return out


def lib_versions():
    import torch, transformers, vllm
    return {"vllm": vllm.__version__, "torch": torch.__version__,
            "transformers": transformers.__version__}


def run_identity(args, conds, tracks, items_sha, chat_template, versions):
    ident = {"model": args.model, "revision": args.revision,
             "tokenizer_revision": args.tokenizer_revision, "tag": args.tag,
             "split": args.split, "code_sha256": sha256_file(__file__),
             "items_sha256": sorted(items_sha), "conditions": conds, "tracks": tracks,
             "samples": args.samples, "sampling": sampling_spec(args.samples),
             "protocol": protocol_constants(args),
             "chat_template_sha256": hashlib.sha256((chat_template or "").encode()).hexdigest(),
             "versions": versions}
    return json.loads(json.dumps(ident))        # JSON-normalised, comparable with the file


def run_id_of(identity):
    blob = json.dumps(identity, sort_keys=True, ensure_ascii=True).encode()
    return hashlib.sha256(blob).hexdigest()[:RUN_ID_LEN]


def run_paths(out_dir, identity, run_id):
    base = os.path.join(out_dir, f"{identity['split']}_{identity['tag']}_{run_id}")
    return base + ".jsonl", base + ".manifest.json", base + ".runs.jsonl"


def check_run(out_dir, identity):
    """Before the model is loaded: verify an existing manifest (resume) or refuse rows
    without one. Writes nothing. Returns (run_id, out)."""
    run_id = run_id_of(identity)
    out, man, _ = run_paths(out_dir, identity, run_id)
    if os.path.exists(man):
        _verify_manifest(man, run_id, identity)
    elif os.path.exists(out):
        sys.exit(f"ABORT: {out} exists without a manifest; refusing to append to an "
                 f"unidentified run.")
    return run_id, out


def _verify_manifest(man, run_id, identity):
    try:
        with open(man, encoding="utf-8") as f:
            old = json.load(f)
        if not isinstance(old, dict):
            raise ValueError("not a JSON object")
    except (OSError, ValueError) as e:
        sys.exit(f"ABORT: manifest {man} is unreadable ({e}). Refusing to resume; restore it "
                 f"from the run log or start a new run.")
    if old.get("run_id") != run_id or old.get("identity") != identity:
        oi = old.get("identity", {})
        diff = sorted(k for k in set(oi) | set(identity) if oi.get(k) != identity.get(k))
        sys.exit(f"ABORT: manifest {man} does not match this invocation "
                 f"(differs in {diff or ['run_id']}). Refusing to resume or overwrite; "
                 f"use a new run.")


def open_run(out_dir, identity, info):
    """Create or verify the immutable manifest; never overwrite it. Returns (run_id, out).
    main() calls it only after the model has loaded (check_run() runs before), so a job
    that dies in model loading leaves no manifest of a run that never wrote a row."""
    run_id = run_id_of(identity)
    out, man, log = run_paths(out_dir, identity, run_id)
    if os.path.exists(man):
        _verify_manifest(man, run_id, identity)
    else:
        if os.path.exists(out):
            sys.exit(f"ABORT: {out} exists without a manifest; refusing to append to an "
                     f"unidentified run.")
        tmp = f"{man}.tmp.{os.getpid()}"                      # write, fsync, then link:
        with open(tmp, "x", encoding="utf-8") as f:           # a killed job never leaves a
            json.dump({"run_id": run_id, "identity": identity,  # half-written manifest
                       "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()},
                      f, indent=2, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(tmp, man)                                 # fails if man exists: never overwrite
        except FileExistsError:
            os.unlink(tmp)
            sys.exit(f"ABORT: manifest {man} appeared while this run started; refusing to "
                     f"overwrite it.")
        except OSError:                                       # no hard links on this filesystem
            if os.path.exists(man):
                os.unlink(tmp)
                sys.exit(f"ABORT: manifest {man} exists; refusing to overwrite it.")
            os.replace(tmp, man)
        else:
            os.unlink(tmp)
    with open(log, "a", encoding="utf-8") as f:              # append-only invocation log
        f.write(json.dumps(dict(info, run_id=run_id, argv=sys.argv,
                                time_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                                host=socket.gethostname(),
                                slurm_job=os.environ.get("SLURM_JOB_ID"))) + "\n")
    return run_id, out


def clean_resume(path, run_id, protocol=None):
    """Keys of finished rows. protocol (if given): every row must carry it (rows without a
    protocol field are base); the run_id already separates protocols, this is defensive."""
    done = set()
    if not os.path.exists(path):
        return done
    with open(path, "rb") as f:
        data = f.read()
    if data and not data.endswith(b"\n"):          # drop a line cut by preemption
        data = data[: data.rfind(b"\n") + 1]
        with open(path, "wb") as f:
            f.write(data)
    for ln, line in enumerate(data.split(b"\n"), 1):   # not str.splitlines(): rows written
        if not line.strip():                    # with ensure_ascii=False may contain U+2028,
            continue                            # U+2029 or U+0085 inside a JSON string
        try:
            r = json.loads(line.decode("utf-8"))
            if not isinstance(r, dict):
                raise ValueError("not a JSON object")
            key = (r["source"], r["id"], r["condition"], r["track"], r["sample"])
        except (ValueError, KeyError) as e:     # JSONDecodeError and UnicodeDecodeError too
            sys.exit(f"ABORT: malformed row at line {ln} in {path} ({type(e).__name__}: {e}); "
                     f"refusing to resume. Only a cut last line is dropped automatically; "
                     f"restore the file or start a new run.")
        if r.get("run_id") != run_id:
            sys.exit(f"ABORT: row with run_id {r.get('run_id')} in {path} (expected {run_id})")
        if protocol is not None and r.get("protocol", "base") != protocol:
            sys.exit(f"ABORT: row with protocol {r.get('protocol', 'base')!r} in {path} "
                     f"(expected {protocol!r})")
        if key in done:
            sys.exit(f"ABORT: duplicate key in {path}: {key}")
        done.add(key)
    return done


def load_items(paths, split):
    items, seen = [], set()
    for p in paths:
        with open(p, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                it = json.loads(line)
                if it.get("split") != split:
                    sys.exit(f"ABORT: item {it.get('id')} in {p} has split "
                             f"{it.get('split')!r}, expected {split!r}")
                key = (it["source"], it["id"])
                if key in seen:
                    sys.exit(f"ABORT: duplicate item {key}")
                seen.add(key)
                items.append(it)
    return items


def append_rows(path, rows):
    with open(path, "a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--revision", required=True, help="full 40-hex commit sha of the weights")
    ap.add_argument("--tokenizer-revision", default=None, help="defaults to --revision")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--split", required=True, choices=["calib", "confirm"])
    ap.add_argument("--items", nargs="+", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--conditions", default=DEFAULT_CONDITIONS)
    ap.add_argument("--tracks", default=DEFAULT_TRACKS)
    ap.add_argument("--samples", type=int, default=4)
    ap.add_argument("--max-model-len", type=int, default=8192)
    ap.add_argument("--enable-thinking", choices=["auto", "true", "false"], default="auto")
    ap.add_argument("--protocol", choices=PROTOCOLS, default="base",
                    help="base = pre-registered protocol; sfe = mitigation W1 (PLAN_v3 §11)")
    args = ap.parse_args(argv)
    args.tokenizer_revision = args.tokenizer_revision or args.revision
    for name, rev in (("--revision", args.revision), ("--tokenizer-revision", args.tokenizer_revision)):
        if not SHA_RE.fullmatch(rev):
            sys.exit(f"ABORT: {name} must be a full 40-hex commit sha (see revisions.tsv), got {rev!r}")
    conds = args.conditions.split(",")
    tracks = args.tracks.split(",")
    bad = [c for c in conds if c not in ["LP"] + CONDITIONS] + \
          [t for t in tracks if t not in ("natural", "prefix")]
    if bad:
        sys.exit(f"ABORT: unknown condition/track {bad}")
    dup = sorted({x for x in conds if conds.count(x) > 1} | {x for x in tracks if tracks.count(x) > 1})
    if dup:
        sys.exit(f"ABORT: duplicate condition/track {dup}; each cell is run once")
    if args.samples < 0:
        sys.exit(f"ABORT: --samples must be >= 0 (0 = greedy only), got {args.samples}")
    if "LP" not in conds and not any(c != "LP" and not (t == "prefix" and c == "F0")
                                     for c in conds for t in tracks):
        sys.exit(f"ABORT: --conditions {conds} x --tracks {tracks} is an empty set of cells "
                 f"(F0 has no prefix track)")
    if not TAG_RE.fullmatch(args.tag):
        sys.exit(f"ABORT: --tag must match {TAG_RE.pattern} (it becomes part of a file name), "
                 f"got {args.tag!r}")
    if args.split == "confirm":
        shas = sorted(sha256_file(p) for p in args.items)
        # a mitigation arm may run a subset of the pre-registered files (pilot.sh sfe: PRS
        # only); the base run needs exactly the pre-registered set
        subset_ok = (args.protocol != "base" and bool(shas) and len(set(shas)) == len(shas)
                     and set(shas) <= set(PREREG_CONFIRM_SHA256))
        if shas != PREREG_CONFIRM_SHA256 and not subset_ok:
            sys.exit(f"ABORT: --split confirm needs the pre-registered confirmation items files "
                     f"(sha256 {[s[:12] for s in PREREG_CONFIRM_SHA256]}), got "
                     f"{[s[:12] for s in shas]}; copy prs_confirm.jsonl / t2_confirm.jsonl again")
    thinking = {"auto": None, "true": True, "false": False}[args.enable_thinking]

    from huggingface_hub import snapshot_download
    snap = snapshot_download(args.model, revision=args.revision, local_files_only=True)
    if os.path.basename(os.path.normpath(snap)) != args.revision:
        sys.exit(f"ABORT: local snapshot {snap} is not revision {args.revision}")
    items = load_items(args.items, args.split)
    tok = AutoTokenizer.from_pretrained(args.model, revision=args.tokenizer_revision)
    identity = run_identity(args, conds, tracks, [sha256_file(p) for p in args.items],
                            tok.chat_template, lib_versions())
    os.makedirs(args.out_dir, exist_ok=True)
    check_protocol_dir(args.out_dir, args.protocol)
    run_id, out = check_run(args.out_dir, identity)          # refusals before the GPU is used
    done = clean_resume(out, run_id, args.protocol)
    llm = LLM(model=args.model, revision=args.revision, tokenizer_revision=args.tokenizer_revision,
              max_model_len=args.max_model_len, gpu_memory_utilization=GPU_MEM, seed=LLM_SEED)
    # the manifest is written only once the model has loaded: an OOM / init failure leaves
    # no manifest of a run that never wrote a row (analyze would count it as a second run)
    run_id, out = open_run(args.out_dir, identity, {"snapshot": snap,
                                                    "items_files": args.items,
                                                    "analysis_sha256": analysis_shas()})
    print(f"[{args.tag}] run_id={run_id} protocol={args.protocol} out={out}", flush=True)
    spec = identity["sampling"]
    params = {"LP": SamplingParams(**spec["LP"])}
    stamp = {"model": args.tag, "run_id": run_id, "split": args.split, "protocol": args.protocol}

    def lp_probe():
        todo = [it for it in items if (it["source"], it["id"], "LP", "prefix", 0) not in done]
        if todo:
            append_rows(out, [dict(r, **stamp) for r in
                              emission_logprob(llm, tok, todo, thinking, params["LP"])])
        print(f"[{args.tag}] LP probe: {len(todo)} done", flush=True)

    # Order (PLAN_v3 §7.4 item 5): sample (greedy first) -> track (as listed) -> condition (as
    # listed); the LP probe runs right after the greedy cells. pilot.sh lists prefix first and
    # N, Einf first, so the primary PRS cells are the first rows written.
    for sample in range(1 + args.samples):
        if sample == 1 and "LP" in conds:
            lp_probe()
        for track in tracks:
            for cond in conds:
                if cond == "LP" or (track == "prefix" and cond == "F0"):
                    continue
                todo = [it for it in items
                        if (it["source"], it["id"], cond, track, sample) not in done
                        and (cond in T2_CONDITIONS or it["source"] == "prs")]
                for i in range(0, len(todo), CHUNK):
                    chunk = todo[i:i + CHUNK]
                    states = run_cell(llm, tok, chunk, cond, track,
                                      spec[f"{sample}:{cond}"], thinking, sample, args.protocol)
                    append_rows(out, [dict(stamp, **{
                        "source": st["item"]["source"], "id": st["item"]["id"],
                        "condition": cond, "track": track, "sample": sample,
                        "kind": st["item"].get("kind"), "question": st["item"]["question"],
                        "golden_answers": st["item"]["golden_answers"],
                        "spans": st["spans"], "n_search": st["n_search"], "end": st["end"]})
                        for st in states])
                print(f"[{args.tag}] sample={sample} {cond}/{track}: {len(todo)} done", flush=True)
    if args.samples == 0 and "LP" in conds:
        lp_probe()
    print(f"[{args.tag}] RUN DONE run_id={run_id}", flush=True)


if __name__ == "__main__":
    main()
