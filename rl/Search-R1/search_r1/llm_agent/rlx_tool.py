"""rlx: the search tool used in training, with injected failures.

Pure Python (no torch), so it can be unit-tested on a laptop.

- Each question carries its own paragraphs (HotpotQA distractor setting: 2 gold + 8
  distractors); a search ranks them with BM25 and returns the top k, so no retrieval server
  or Wikipedia index is needed.
- With probability fail_prob a question's every search fails at a given training step,
  either empty or with an error. The state is a hash of (seed, step, index), so every
  rollout of one question in a GRPO group sees the same condition.
- The failure texts match the evaluation harness (babel/harness.py): an empty failure is
  "<information></information>", an error is ERROR_TEXT inside the block.
"""
import hashlib
import math
import re
from collections import defaultdict

ERROR_TEXT = "Error: search service unavailable."
_TOKEN = re.compile(r"\w+")


def fail_kind(seed, step, index, fail_prob):
    """None, 'empty' or 'error' for one question at one training step."""
    if fail_prob <= 0:
        return None
    h = hashlib.sha256(f"{seed}|{step}|{index}".encode()).digest()
    u = int.from_bytes(h[:8], "big") / 2 ** 64
    if u >= fail_prob:
        return None
    return "empty" if h[8] % 2 == 0 else "error"


def bm25_topk(query, docs, k=3, k1=1.5, b=0.75):
    """Top k of docs ([(title, text)]) for query; ties keep the original order."""
    toks = [_TOKEN.findall(f"{t} {x}".lower()) for t, x in docs]
    q = _TOKEN.findall(query.lower())
    n = len(toks)
    avg = sum(len(t) for t in toks) / max(n, 1)
    df = defaultdict(int)
    for t in toks:
        for w in set(t):
            df[w] += 1
    scored = []
    for i, t in enumerate(toks):
        tf = defaultdict(int)
        for w in t:
            tf[w] += 1
        s = 0.0
        for w in q:
            if tf[w]:
                idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                s += idf * tf[w] * (k1 + 1) / (tf[w] + k1 * (1 - b + b * len(t) / max(avg, 1)))
        scored.append((-s, i))
    return [docs[i] for _, i in sorted(scored)[:k]]


def passages(docs):
    """Search-R1's format (generation.py _passages2string, harness.passages)."""
    return "".join(f"Doc {i + 1}(Title: {t}) {x}\n" for i, (t, x) in enumerate(docs))


def search_result(query, docs, kind, k=3):
    """Text that goes inside <information>...</information> for one search."""
    if kind == "empty":
        return ""
    if kind == "error":
        return ERROR_TEXT
    return passages(bm25_topk(query, docs, k))
