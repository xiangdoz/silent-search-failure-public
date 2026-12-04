"""Entailment-based evidence scoring (follow-up to the F2 experiment).

Builds (premise chunk, hypothesis) pairs from the verifier-visible trajectory only:
question, tool observations, assistant texts and the final answer. No task
metadata (gold values, relations, fail_index) is read.

Two claim representations:
  R1  end-to-end: the question plus a visible short answer, as one hypothesis.
      Two surface forms: a declarative template ("X is A.") where a template applies,
      and the records' own QA form ("Q A."). Score = max over premise chunks.
  R2  agent-stated: factual sentences taken from the agent's final answer and
      assistant texts. Each is scored (max over chunks), then aggregated by product,
      minimum, Frechet bounds and mean.

Premises are the visible non-empty records, deduplicated, in observation order,
packed into chunks of whole records (records are never split) so that
cross-record evidence chains stay together whenever they fit in one chunk.

The model is injected as a callable `score_pairs(list[(premise, claim)]) -> list[float]`,
so everything except MiniCheckScorer runs without weights.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from frec.graph import EvidenceGraph
from frec.trajectory import extract_trajectory
from frec.v3_claims import tool_documents

CHUNK_WORDS = 400          # MiniCheck default is 500 words; leave room for the claim
OVERLAP_WORDS = 100        # records carried into the next chunk when several are needed
META = re.compile(r"\b(i|i'm|i've|i'll|let me|let's|search|searching|searched|results?|"
                  r"could not|couldn't|cannot|can't|unable|not find|no information|need to|"
                  r"try|tool|query|queries|database|records?|appears?|seems?|unknown)\b", re.I)
ANSWER_TAG = re.compile(r"</?answer>", re.I)
BOLD = re.compile(r"\*\*(.+?)\*\*")
DASH_SPLIT = re.compile(r"\s+[—–-]\s+")
SENTENCE_SPLIT = re.compile(r"(?<=[.!])\s+")


def pair_key(premise: str, claim: str) -> str:
    return hashlib.sha256((premise + "\x1f" + claim).encode("utf8")).hexdigest()


def clean(text: str) -> str:
    text = ANSWER_TAG.sub("", text or "")
    return re.sub(r"\s+", " ", text.replace("**", "")).strip()


# ------------------------------------------------------------------ premises

def visible_records(row: Mapping[str, Any]) -> List[str]:
    """Distinct visible record texts, in observation order."""
    seen, out = set(), []
    for evidence in extract_trajectory(dict(row)).evidence:
        for doc in tool_documents(evidence.content):
            text = doc["text"].strip()
            if not text:
                continue
            title = doc["title"].strip()
            if title and title.lower() not in text.lower():
                text = f"{title}: {text}"
            if text not in seen:
                seen.add(text)
                out.append(text)
    return out


def chunk_records(records: Sequence[str], max_words: int = CHUNK_WORDS,
                  overlap_words: int = OVERLAP_WORDS) -> List[str]:
    """Greedy packing of whole records; consecutive chunks share trailing records."""
    if not records:
        return []
    chunks, current, count = [], [], 0
    for record in records:
        words = len(record.split())
        if current and count + words > max_words:
            chunks.append("\n".join(current))
            carried, carried_words = [], 0
            for previous in reversed(current):
                w = len(previous.split())
                if carried_words + w > overlap_words:
                    break
                carried.insert(0, previous)
                carried_words += w
            current, count = carried, carried_words
        current.append(record)
        count += words
    chunks.append("\n".join(current))
    return chunks


# ---------------------------------------------------------------- hypotheses

def short_answer(answer: str) -> Tuple[Optional[str], str]:
    """Visible short answer from the final-answer text, and how it was found."""
    raw = ANSWER_TAG.sub("", answer or "").strip()
    if not raw:
        return None, "none"
    bold = BOLD.findall(raw)
    if bold:
        return clean(bold[-1]).rstrip("."), "bold"
    parts = DASH_SPLIT.split(raw, maxsplit=1)
    if len(parts) == 2 and len(parts[0].split()) <= 8:
        return clean(parts[0]).rstrip("."), "before_dash"
    text = clean(raw).rstrip(".")
    if len(text.split()) <= 8:
        return text, "whole"
    return None, "explanation_only"


TEMPLATES = (
    (re.compile(r"^(what|who) (is|was|are|were) (.+?)\?$", re.I), lambda m, a: f"{m.group(3)} {m.group(2)} {a}."),
    (re.compile(r"^where (was|were|is) (.+?) born\?$", re.I), lambda m, a: f"{m.group(2)} {m.group(1)} born in {a}."),
    (re.compile(r"^who (created|founded|developed|wrote|invented|designed|established) (.+?)\?$", re.I),
     lambda m, a: f"{a} {m.group(1)} {m.group(2)}."),
)


def capitalize(text: str) -> str:
    return text[:1].upper() + text[1:] if text else text


def r1_hypotheses(question: str, answer: str) -> Dict[str, Any]:
    q = clean(question)
    short, how = short_answer(answer)
    if short is None:
        return {"short_answer": None, "short_answer_source": how, "template": None,
                "r1_decl": None, "r1_qa": None}
    decl, template = None, None
    for index, (pattern, build) in enumerate(TEMPLATES):
        match = pattern.match(q)
        if match:
            decl, template = capitalize(build(match, short)), index
            break
    qa = f"{q} {short}."
    return {"short_answer": short, "short_answer_source": how, "template": template,
            "r1_decl": decl or qa, "r1_qa": qa}


def agent_claims(row: Mapping[str, Any]) -> List[str]:
    """Factual sentences stated by the agent (final answer first, then assistant texts)."""
    texts = [str((row.get("turns") or [{}])[-1].get("answer") or "")]
    for message in row.get("messages") or []:
        if message.get("role") == "assistant" and message.get("content"):
            texts.append(str(message["content"]))
    claims, seen = [], set()
    for text in texts:
        body = clean(text)
        parts = DASH_SPLIT.split(body, maxsplit=1)
        if len(parts) == 2 and len(parts[0].split()) <= 8:
            body = parts[1]  # the leading short answer is not a sentence
        for sentence in SENTENCE_SPLIT.split(body):
            sentence = sentence.strip()
            if len(sentence.split()) < 4 or "?" in sentence or META.search(sentence):
                continue
            sentence = sentence if sentence.endswith(".") else sentence + "."
            key = sentence.lower()
            if key not in seen:
                seen.add(key)
                claims.append(sentence)
    return claims


# ------------------------------------------------------------------- scoring

def build_pairs(row: Mapping[str, Any]) -> Dict[str, Any]:
    """Everything needed to score one trajectory, without running a model."""
    records = visible_records(row)
    chunks = chunk_records(records)
    hyp = r1_hypotheses(str(row.get("question", "")), str((row.get("turns") or [{}])[-1].get("answer") or ""))
    claims = agent_claims(row)
    pairs = []
    for chunk in chunks:
        for claim in {hyp["r1_decl"], hyp["r1_qa"], *claims} - {None}:
            pairs.append((chunk, claim))
    return {"records": len(records), "chunks": chunks, "hyp": hyp, "claims": claims, "pairs": pairs}


def aggregate(built: Mapping[str, Any], prob: Callable[[str, str], float]) -> Dict[str, Any]:
    """Max over chunks per claim; R1 scores; R2 aggregations."""
    chunks = built["chunks"]

    def support(claim: Optional[str]) -> Optional[float]:
        if claim is None:
            return None
        return max((prob(chunk, claim) for chunk in chunks), default=0.0)

    hyp = built["hyp"]
    out = {
        "n_records": built["records"], "n_chunks": len(chunks), "multi_chunk": len(chunks) > 1,
        "short_answer_source": hyp["short_answer_source"], "template": hyp["template"],
        "r1_decl": support(hyp["r1_decl"]), "r1_qa": support(hyp["r1_qa"]),
        "r2_n_claims": len(built["claims"]),
    }
    strengths = [support(c) for c in built["claims"]]
    out["r2_claim_scores"] = strengths
    if strengths:
        graph = EvidenceGraph()
        for i, s in enumerate(strengths):
            graph.add_leaf(f"c{i}", s)
        graph.add_and("root", [f"c{i}" for i in range(len(strengths))])
        bounds = graph.frechet("root")
        out.update(r2_product=graph.independence("root"), r2_min=min(strengths),
                   r2_frechet_lower=bounds.lower, r2_frechet_upper=bounds.upper,
                   r2_mean=sum(strengths) / len(strengths))
    else:
        out.update(r2_product=None, r2_min=None, r2_frechet_lower=None, r2_frechet_upper=None, r2_mean=None)
    return out


class MiniCheckScorer:
    """lytang/MiniCheck-Flan-T5-Large, replicating its bundled inference code:
    input 'predict: ' + doc + '</s>' + claim; one decoder step from token 0;
    softmax over token ids [3, 209]; P(supported) = index 1."""

    MODEL = "lytang/MiniCheck-Flan-T5-Large"

    def __init__(self, threads: Optional[int] = None, max_input_length: int = 2048):
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
        if threads:
            torch.set_num_threads(threads)
        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(self.MODEL)
        self.model = AutoModelForSeq2SeqLM.from_pretrained(self.MODEL).eval()
        self.max_input_length = max_input_length

    def __call__(self, pairs: Sequence[Tuple[str, str]], batch_size: int = 8) -> List[float]:
        torch = self.torch
        eos = self.tokenizer.eos_token
        out = []
        with torch.inference_mode():
            for start in range(0, len(pairs), batch_size):
                batch = pairs[start:start + batch_size]
                inputs = self.tokenizer(["predict: " + eos.join([doc, claim]) for doc, claim in batch],
                                        max_length=self.max_input_length, truncation=True, padding=True,
                                        return_tensors="pt")
                decoder = torch.zeros((inputs["input_ids"].size(0), 1), dtype=torch.long)
                logits = self.model(**inputs, decoder_input_ids=decoder).logits.squeeze(1)
                probs = torch.softmax(logits[:, torch.tensor([3, 209])], dim=-1)[:, 1]
                out.extend(float(p) for p in probs)
        return out
