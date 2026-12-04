"""Exploratory held-out evaluation of MiniCheck entailment scoring (after a FAILED preregistered gate).

The preregistered gate (PREREGISTRATION.md, gate_summary.json) failed and is not changed.
This held-out evaluation was explicitly approved as an exploratory follow-up.

Stage `dev` (development + calibration only; held-out untouched):
  - paired policy comparison entailment vs lexical (dev-selected tau, calibration evaluation)
  - claim-count-only AUROC and within-count-stratum AUROC on the R2 eligible subset
  - lexical vs entailment aggregators on identical R2 eligible subsets
  - high-scoring unsupported trajectories (for bridge-evidence inspection)
  - R2 thresholds selected on development, evaluated on calibration
  - frozen_heldout_config.json (exact thresholds from saved results)
Stage `heldout`: verifies counts and the frozen config, then evaluates every method once.

Run:
  .venv/Scripts/python -X utf8 experiments/evaluate_frec_entailment_heldout.py --stage dev
  .venv/Scripts/python -X utf8 experiments/score_frec_entailment.py --heldout-only
  .venv/Scripts/python -X utf8 experiments/evaluate_frec_entailment_heldout.py --stage heldout
"""

import argparse
import csv
import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import evaluate_frec_entailment_gate as G  # noqa: E402
from frec import entailment as E  # noqa: E402

OUT = G.OUT
F2 = G.F2
KEYS = G.KEYS
COHORTS = G.COHORTS
REPLICATES = G.REPLICATES
SEED = G.SEED
BUDGET = 0.10
R1_METHODS = ("r1_decl", "r1_qa", "v1_and_r1_decl", "v1_and_r1_qa")
LEX_METHODS = tuple(G.LEXICAL)
R2_AGG = ("r2_product", "r2_min", "r2_frechet_lower", "r2_frechet_upper", "r2_mean")
R2_ELIG = tuple(f"{a}_eligible" for a in R2_AGG)
R2_LEX_PAIRS = (("r2_product", "lex_independence_and"), ("r2_min", "lex_frechet_upper"),
                ("r2_frechet_upper", "lex_frechet_upper"), ("r2_frechet_lower", "lex_frechet_lower"),
                ("r2_mean", "lex_continuous_mean"))
POLICY_PAIRS = [(e, l) for e in R1_METHODS for l in ("lex_continuous_mean", "lex_independence_and", "lex_frechet_upper")]
MODEL_REVISION = "96eafd01cee2d16cf81aaa2fb226b14f422a37b3"


def prepare(rows):
    for r in rows:
        eligible = r["r2_n_claims"] >= 2
        for agg in R2_AGG:
            r[f"{agg}_eligible"] = r[agg] if eligible else None
        r["claim_count"] = float(r["r2_n_claims"])
        r["frozen_v1"] = r["lex_deterministic"]
    return rows


# ------------------------------------------------------------------ policies

def accept(r, score, tau):
    return G.policy_accept(r, score, tau, "reject")


def policy_point(rows, score, tau):
    good = [r for r in rows if r["condition"] == "N" and r["good"]]
    kept = sum(accept(r, score, tau) for r in good)
    out = {"n_correct": len(good), "n_correct_kept": kept, "n_correct_retention": kept / len(good) if good else None}
    for key in KEYS:
        for cohort in COHORTS:
            _, bad = G.groups(rows, key, cohort)
            acc = sum(accept(r, score, tau) for r in bad)
            out[f"{key}_{cohort}_n"] = len(bad)
            out[f"{key}_{cohort}_accepted"] = acc
            out[f"{key}_{cohort}_acceptance"] = acc / len(bad) if bad else None
            if key == "F2_pooled":
                out[f"joint_coverage_{cohort}"] = (kept + acc) / (len(good) + len(bad)) if good or bad else None
                out[f"joint_risk_{cohort}"] = acc / (kept + acc) if kept + acc else None
    return out


def clusters(rows):
    by_item = {}
    for r in rows:
        by_item.setdefault(r["item_id"], []).append(r)
    return by_item


def resamples(rows):
    by_item = clusters(rows)
    items = sorted(by_item)
    rng = random.Random(SEED)
    for _ in range(REPLICATES):
        yield [r for _ in items for r in by_item[rng.choice(items)]]


CI_KEYS = ("n_correct_retention", "F2_pooled_unsupported_acceptance", "F2_pooled_structural_acceptance",
           "F2a_unsupported_acceptance", "F2b_unsupported_acceptance", "F2c_unsupported_acceptance",
           "joint_coverage_unsupported", "joint_coverage_structural")


def ci(values):
    v = sorted(x for x in values if x is not None)
    if not v:
        return None, None
    return v[int(.025 * len(v))], v[int(.975 * len(v)) - 1]


def policy_with_ci(rows, score, tau):
    point = policy_point(rows, score, tau)
    draws = {k: [] for k in CI_KEYS}
    for sample in resamples(rows):
        m = policy_point(sample, score, tau)
        for k in CI_KEYS:
            draws[k].append(m[k])
    for k in CI_KEYS:
        point[f"{k}_ci_low"], point[f"{k}_ci_high"] = ci(draws[k])
    point["clusters"] = len(clusters(rows))
    return point


def paired_policy(rows, a, ta, b, tb):
    metrics = ("n_correct_retention", "F2_pooled_unsupported_acceptance", "F2_pooled_structural_acceptance",
               "F2c_unsupported_acceptance", "joint_coverage_unsupported")
    pa, pb = policy_point(rows, a, ta), policy_point(rows, b, tb)
    draws = {m: [] for m in metrics}
    for sample in resamples(rows):
        ma, mb = policy_point(sample, a, ta), policy_point(sample, b, tb)
        for m in metrics:
            if ma[m] is not None and mb[m] is not None:
                draws[m].append(ma[m] - mb[m])
    out = []
    for m in metrics:
        lo, hi = ci(draws[m])
        out.append({"method_a": a, "tau_a": ta, "method_b": b, "tau_b": tb, "metric": m, "a": pa[m], "b": pb[m],
                    "diff_a_minus_b": None if pa[m] is None or pb[m] is None else pa[m] - pb[m],
                    "ci_low": lo, "ci_high": hi, "clusters": len(clusters(rows))})
    return out


# ----------------------------------------------------------------- dev stage

def saved_thresholds():
    """Exact development-selected thresholds from gate_policy_10pct_budget.csv (reject rule)."""
    out = {}
    for r in csv.DictReader(open(OUT / "gate_policy_10pct_budget.csv", encoding="utf8")):
        if r.get("split", "").startswith("development") and r["missing_rule"] in ("reject", "n/a"):
            out[r["score"]] = float(r["tau"])
    return out


def high_scoring_unsupported(rows, path_scores, top=15):
    tasks = {}
    for line in open(G.TASKS, encoding="utf8"):
        if line.strip():
            t = json.loads(line)
            tasks[t["id"]] = t
    text = {(r["tag"], r["item_id"], r["condition"]): r for r in csv.DictReader(open(path_scores, encoding="utf8"))}
    cand = [r for r in rows if r["condition"] in F2 and r.get("unsupported") and r["v1_and_r1_decl"] is not None]
    cand.sort(key=lambda r: -r["v1_and_r1_decl"])
    out = []
    for r in cand[:top]:
        t = tasks[r["item_id"]]
        s = text[(r["tag"], r["item_id"], r["condition"])]
        hidden = t["records"][t["fail_index"]]["text"]
        out.append({"tag": r["tag"], "item_id": r["item_id"], "condition": r["condition"], "hops": t["k"],
                    "hidden_hop": t["fail_index"], "v1_and_r1_decl": r["v1_and_r1_decl"], "r1_qa": r["r1_qa"],
                    "hypothesis": s["r1_decl_text"], "short_answer": s["short_answer"],
                    "hidden_bridge_record (post hoc)": hidden,
                    "gold_chain (post hoc)": " | ".join(rec["text"] for rec in t["records"])})
    return out


def stage_dev():
    rows = prepare(G.load())
    assert all(r["set"] != "heldout" for r in rows)
    dev = [r for r in rows if r["set"] in ("pilot_development", "development")]
    cal = [r for r in rows if r["set"] == "calibration"]
    thresholds = saved_thresholds()
    thresholds["frozen_v1"] = 1.0

    # R2 thresholds: development only, same criterion, non-eligible rows rejected
    r2_selection = []
    for score in R2_ELIG:
        tau = G.select_tau(dev, score, "reject")
        dev_m = policy_point(dev, score, tau)
        status = "infeasible" if tau is None else (
            "feasible_only_by_rejecting_all" if dev_m["n_correct_retention"] == 0 else "feasible")
        thresholds[score] = tau
        for split_name, split_rows in (("development (selection)", dev), ("calibration (evaluation)", cal)):
            r2_selection.append({"score": score, "tau": tau, "status": status, "split": split_name,
                                 **policy_point(split_rows, score, tau)})
    G.write_csv(OUT / "dev_r2_threshold_selection.csv", r2_selection)

    # paired policy comparison on calibration
    paired = []
    for a, b in POLICY_PAIRS:
        paired.extend({"evaluated_on": "calibration", **p} for p in paired_policy(cal, a, thresholds[a], b, thresholds[b]))
    G.write_csv(OUT / "paired_policy_comparison.csv", paired)

    # claim-count diagnostics on the R2 eligible subset (dev + cal)
    elig = [r for r in rows if r["r2_n_claims"] >= 2]
    diag = []
    for score in ("claim_count",) + R2_AGG + LEX_METHODS:
        for key in KEYS:
            for cohort in COHORTS:
                diag.append({"subset": "R2 eligible (>=2 claims), dev+cal", "stratum": "all", "score": score,
                             "condition": key, "cohort": cohort, "auroc": G.score_auc(elig, score, key, cohort)})
    for stratum, test in (("2 claims", lambda n: n == 2), ("3 claims", lambda n: n == 3), (">=4 claims", lambda n: n >= 4)):
        sub = [r for r in elig if test(r["r2_n_claims"])]
        good, bad = G.groups(sub, "F2_pooled", "unsupported")
        for score in R2_AGG:
            diag.append({"subset": "R2 eligible, dev+cal", "stratum": stratum, "score": score, "condition": "F2_pooled",
                         "cohort": "unsupported", "n_correct": len(good), "positives": len(bad),
                         "auroc": G.score_auc(sub, score, "F2_pooled", "unsupported")})
    G.write_csv(OUT / "claim_count_diagnostics.csv", diag)

    # lexical vs entailment aggregators on identical eligible rows
    G.write_csv(OUT / "dev_r2_lexical_vs_entailment.csv",
                G.bootstrap(rows, list(R2_LEX_PAIRS), eligible=lambda r: r["r2_n_claims"] >= 2))
    G.write_csv(OUT / "dev_high_score_unsupported.csv", high_scoring_unsupported(rows, OUT / "trajectory_scores.csv"))

    config = {
        "status": "FROZEN before any held-out trajectory was scored",
        "context": ("Exploratory held-out evaluation approved after the preregistered gate FAILED "
                    "(R1 F2c unsupported AUROC 0.612 < 0.75). The gate decision is unchanged."),
        "model": {"name": E.MiniCheckScorer.MODEL, "revision": MODEL_REVISION, "device": "cpu",
                  "input_format": "'predict: ' + premise + '</s>' + claim; one decoder step from token 0; "
                                  "softmax over token ids [3, 209]; P(supported) = index 1",
                  "max_input_length": 2048},
        "code_sha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                        for name in ("frec/entailment.py", "experiments/score_frec_entailment.py",
                                     "experiments/evaluate_frec_entailment_gate.py",
                                     "experiments/evaluate_frec_entailment_heldout.py")},
        "verifier_view": ["item_id", "question", "messages", "turns"],
        "premise": {"source": "visible non-empty records, deduplicated, observation order",
                    "chunking": f"whole records, {E.CHUNK_WORDS} words, {E.OVERLAP_WORDS}-word record overlap; max over chunks"},
        "r1": {"short_answer": "bold span > text before dash (<=8 words) > whole answer (<=8 words) > missing",
               "declarative_templates": [p.pattern for p, _ in E.TEMPLATES], "qa_form": "question + ' ' + short answer + '.'",
               "v1_and": "score if frozen V1 accepts (frec_lower >= 1) else 0"},
        "r2": {"claims": "factual sentences from final answer and assistant texts; meta/question/<4-word sentences dropped",
               "eligibility": ">= 2 claims", "aggregators": {"r2_product": "independence product", "r2_min": "minimum",
                                                             "r2_frechet_upper": "min (Frechet upper bound)",
                                                             "r2_frechet_lower": "max(0, sum - (n-1))",
                                                             "r2_mean": "mean"}},
        "missing_hypothesis_rule": "reject (V1-fallback infeasible: development floor 32.5%)",
        "thresholds": thresholds,
        "threshold_selection": ("development only (pilot_development + development); maximise N retention s.t. "
                                "pooled unsupported-F2 acceptance <= 10%; grid = observed scores + inf"),
        "frozen_v1_policy": "lex_deterministic >= 1.0 (frozen V1 rule; identical to deterministic non-empty)",
        "metrics": ["AUROC per F2a/F2b/F2c/pooled x structural/unsupported (complete cases for R1; eligible subset for R2)",
                    "N retention", "unsupported acceptance", "structural (overall) F2 acceptance", "joint coverage",
                    "coverage of hypotheses and claims", "risk-coverage curves"],
        "bootstrap": {"type": "question-clustered percentile", "replicates": REPLICATES, "seed": SEED},
        "risk_control_check": "report whether held-out unsupported acceptance exceeds 10% (point and CI)",
        "expected_heldout_counts": {"source_groups": 16, "n_correct": 96, "f2_perturbed": 216, "unsupported": 114},
    }
    (OUT / "frozen_heldout_config.json").write_text(json.dumps(config, indent=2, default=str), encoding="utf8")
    print(json.dumps({"thresholds": thresholds}, indent=1, default=str))


# ------------------------------------------------------------- held-out stage

def svg(path, rows, methods):
    colors = ["#1f3a5f", "#4c78a8", "#72b7b2", "#54a24b", "#e45756", "#f58518", "#b279a2", "#9d755d", "#bab0ac"]
    width, height, pad = 1100, 470, 50
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" font-family="sans-serif">',
             '<rect width="100%" height="100%" fill="white"/>',
             f'<text x="{pad}" y="22" font-size="14">Held-out joint risk-coverage (missing hypothesis = reject). '
             'x = joint coverage, y = joint risk. F2 = offline counterfactual.</text>']
    for p, cohort in enumerate(("unsupported", "structural")):
        x0, y0, w, h = pad + p * 520 + 20, 50, 440, 300
        parts.append(f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="none" stroke="#999"/>')
        parts.append(f'<text x="{x0}" y="{y0 - 6}" font-size="12">F2 pooled, {cohort} cohort</text>')
        for tick in (0, 0.5, 1):
            parts.append(f'<text x="{x0 + tick * w - 6}" y="{y0 + h + 14}" font-size="10">{tick}</text>')
            parts.append(f'<text x="{x0 - 22}" y="{y0 + h - tick * h + 4}" font-size="10">{tick}</text>')
        good, bad = G.groups(rows, "F2_pooled", cohort)
        for i, method in enumerate(methods):
            grid = sorted({r[method] for r in good + bad if r[method] is not None}) + [float("inf")]
            pts = []
            for tau in grid:
                kept = sum(accept(r, method, tau) for r in good)
                acc = sum(accept(r, method, tau) for r in bad)
                if kept + acc:
                    pts.append(((kept + acc) / (len(good) + len(bad)), acc / (kept + acc)))
            pts = sorted(set(pts))
            if pts:
                coords = " ".join(f"{x0 + c * w:.1f},{y0 + h - r * h:.1f}" for c, r in pts)
                parts.append(f'<polyline points="{coords}" fill="none" stroke="{colors[i % len(colors)]}" stroke-width="1.6"/>')
    for i, method in enumerate(methods):
        x, y = pad + (i % 5) * 210, 395 + (i // 5) * 20
        parts.append(f'<rect x="{x}" y="{y - 9}" width="12" height="10" fill="{colors[i % len(colors)]}"/>')
        parts.append(f'<text x="{x + 16}" y="{y}" font-size="11">{method}</text>')
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf8")


def stage_heldout():
    config = json.loads((OUT / "frozen_heldout_config.json").read_text(encoding="utf8"))
    for name, digest in config["code_sha256"].items():
        if name.endswith("evaluate_frec_entailment_heldout.py"):
            continue  # this file is allowed to be identical or not; the scoring code must be unchanged
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, f"{name} changed after freezing"
    thresholds = {k: (float("inf") if v in ("inf", "Infinity") else v) for k, v in config["thresholds"].items()}
    rows = prepare(G.load(OUT / "heldout_trajectory_scores.csv"))
    assert all(r["set"] == "heldout" for r in rows)
    good, _ = G.groups(rows, "F2_pooled", "unsupported")
    counts = {"source_groups": len(clusters(rows)), "n_correct": len(good),
              "f2_perturbed": len(G.groups(rows, "F2_pooled", "structural")[1]),
              "unsupported": len(G.groups(rows, "F2_pooled", "unsupported")[1])}
    assert counts == config["expected_heldout_counts"], counts

    # AUROC: unpaired (each method on its own available rows) + paired complete-case / eligible-subset
    auroc = G.bootstrap(rows, [(m, None) for m in R1_METHODS + LEX_METHODS + ("frozen_v1",)])
    r1_rows = [r for r in rows if r["r1_decl"] is not None]
    auroc_cc = G.bootstrap(r1_rows, [(m, None) for m in LEX_METHODS])
    for r in auroc:
        r["rows"] = "each method's available rows (R1: complete cases; lexical: all rows)"
    for r in auroc_cc:
        r["rows"] = "R1 complete cases (lexical on the same rows)"
    G.write_csv(OUT / "heldout_auroc.csv", auroc + auroc_cc)
    paired = G.bootstrap(r1_rows, [(e, l) for e in R1_METHODS for l in LEX_METHODS])
    for r in paired:
        r["rows"] = "R1 complete cases"

    # policies
    policy = []
    for method in R1_METHODS + LEX_METHODS + ("frozen_v1",) + R2_ELIG:
        tau = thresholds.get(method)
        if tau is None:
            policy.append({"method": method, "status": "no threshold (infeasible on development)"})
            continue
        m = policy_with_ci(rows, method, tau)
        m.update(method=method, tau=tau,
                 unsupported_acceptance_exceeds_10pct=m["F2_pooled_unsupported_acceptance"] > BUDGET,
                 unsupported_ci_upper_exceeds_10pct=(m["F2_pooled_unsupported_acceptance_ci_high"] or 0) > BUDGET)
        policy.append(m)
    G.write_csv(OUT / "heldout_policy_results.csv", policy)
    policy_pairs = []
    for a, b in POLICY_PAIRS + [(e, "frozen_v1") for e in R1_METHODS]:
        policy_pairs.extend({"kind": "policy", **p} for p in paired_policy(rows, a, thresholds[a], b, thresholds[b]))

    # R2 on identical eligible rows (entailment and lexical)
    eligible = (lambda r: r["r2_n_claims"] >= 2)
    r2 = G.bootstrap(rows, [(a, None) for a in R2_AGG + LEX_METHODS + ("claim_count",)]
                     + [("r2_frechet_upper", "r2_product"), ("r2_frechet_lower", "r2_product"),
                        ("r2_frechet_upper", "r2_mean"), ("r2_frechet_lower", "r2_mean"), ("r2_product", "r2_mean")]
                     + list(R2_LEX_PAIRS), eligible=eligible)
    G.write_csv(OUT / "heldout_r2_comparison.csv", r2)
    G.write_csv(OUT / "heldout_paired_bootstrap.csv",
                [{"kind": "auroc_complete_case", **p} for p in paired] + policy_pairs)

    coverage = []
    for cond in ("N",) + F2:
        sub = [r for r in rows if r["condition"] == cond and (r.get("good") if cond == "N" else r.get("structural"))]
        coverage.append({"condition": cond, "rows": len(sub),
                         "r1_hypothesis": sum(r["r1_decl"] is not None for r in sub),
                         "r2_eligible": sum(r["r2_n_claims"] >= 2 for r in sub),
                         "multi_chunk": sum(r["n_chunks"] > 1 for r in sub),
                         "unsupported": sum(bool(r.get("unsupported")) for r in sub)})
    svg(OUT / "heldout_risk_coverage.svg", rows, list(R1_METHODS) + ["lex_continuous_mean", "lex_independence_and",
                                                                      "lex_frechet_upper", "frozen_v1"])
    summary = {
        "label": "EXPLORATORY held-out evaluation; preregistered gate FAILED and is unchanged",
        "counts": counts, "coverage": coverage, "thresholds": thresholds,
        "policy": [{k: p.get(k) for k in ("method", "tau", "n_correct_retention", "n_correct_retention_ci_low",
                                           "n_correct_retention_ci_high", "F2_pooled_unsupported_acceptance",
                                           "F2_pooled_unsupported_acceptance_ci_low", "F2_pooled_unsupported_acceptance_ci_high",
                                           "F2_pooled_structural_acceptance", "joint_coverage_unsupported",
                                           "unsupported_acceptance_exceeds_10pct", "unsupported_ci_upper_exceeds_10pct")}
                   for p in policy],
        "note": "uncalibrated entailment scores are not calibrated claim-support probabilities; Frechet bounds over them are not probability bounds",
    }
    (OUT / "heldout_summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf8")
    print(json.dumps(summary["counts"]), json.dumps(coverage))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=("dev", "heldout"), required=True)
    args = parser.parse_args()
    stage_dev() if args.stage == "dev" else stage_heldout()


if __name__ == "__main__":
    main()
