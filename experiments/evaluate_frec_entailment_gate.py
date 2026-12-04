"""Development + calibration gate for entailment scoring (no held-out, no thresholds).

Threshold-free comparison of MiniCheck entailment scores with the lexical FREC
scores: AUROC of N correct vs. offline F2 missing-evidence rows, by subtype and
cohort, with question-clustered paired bootstrap CIs for AUROC differences.

R1 (end-to-end) is evaluated on rows where a visible short answer could be
formed (primary), and with "no hypothesis = 0" as a sensitivity check. R2
(agent-stated claims) aggregators are compared on the same eligible subset
(>= 2 claims). No calibration is fitted here.

Preregistered rule: proceed to full evaluation iff an R1 form reaches F2c AUROC
>= 0.75 on the unsupported cohort with the 95% CI excluding 0.5.

Run:  .venv/Scripts/python -X utf8 experiments/evaluate_frec_entailment_gate.py
"""

import csv
import json
import random
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "frec_entailment"
EPISODES = ROOT / "runs" / "frec_nonempty_failure" / "episode_scores.csv"
TASKS = Path(r"D:\11768\silent-search-failure-data") / "data" / "multi_hop_set" / "tasks.jsonl"
F2 = ("F2a", "F2b", "F2c")
KEYS = F2 + ("F2_pooled",)
COHORTS = ("structural", "unsupported")
REPLICATES = 2000
SEED = 11768
LEXICAL = {"lex_continuous_mean": "mean_query_answer_support", "lex_independence_and": "independence_and",
           "lex_frechet_upper": "frechet_and_upper", "lex_frechet_lower": "frechet_and_lower",
           "lex_deterministic": "deterministic_completeness"}
R1 = ("r1_decl", "r1_qa", "v1_and_r1_decl", "v1_and_r1_qa")
R2 = ("r2_product", "r2_min", "r2_frechet_lower", "r2_frechet_upper", "r2_mean")


def num(x):
    return None if x in ("", None, "None") else float(x)


def load(path=None):
    episodes = {(r["tag"], r["item_id"], r["condition"]): r for r in csv.DictReader(open(EPISODES, encoding="utf8"))}
    rows = []
    for r in csv.DictReader(open(path or OUT / "trajectory_scores.csv", encoding="utf8")):
        e = episodes[(r["tag"], r["item_id"], r["condition"])]
        row = {"tag": r["tag"], "item_id": r["item_id"], "condition": r["condition"], "set": r["set"],
               "short_answer_source": r["short_answer_source"], "r2_n_claims": int(r["r2_n_claims"] or 0),
               "n_chunks": int(r["n_chunks"])}
        if r["condition"] == "N":
            row["good"] = e["n_correct"] == "True"
        else:
            row["structural"] = e.get("structural") == "True"
            row["unsupported"] = e.get("unsupported") == "True"
        v1 = float(e["frec_lower"]) >= 1.0
        row["v1"] = v1
        row["disclosed"] = e.get("source_disclosed") == "True"
        row["long_answer"] = r["short_answer_source"] == "explanation_only"
        for k in ("r1_decl", "r1_qa") + R2:
            row[k] = num(r[k])
        for k in ("r1_decl", "r1_qa"):
            row[f"v1_and_{k}"] = None if row[k] is None else (row[k] if v1 else 0.0)
        for name, column in LEXICAL.items():
            row[name] = float(e[column])
        rows.append(row)
    return rows


def auroc(good, bad):
    """P(score of N correct > score of missing-evidence row); ties count 1/2."""
    good, bad = np.asarray(good, float), np.asarray(bad, float)
    if not len(good) or not len(bad):
        return None
    values = np.concatenate([good, bad])
    order = values.argsort(kind="mergesort")
    ranks = np.empty(len(values))
    sorted_values = values[order]
    _, first, counts = np.unique(sorted_values, return_index=True, return_counts=True)
    avg = first + (counts + 1) / 2.0
    ranks[order] = np.repeat(avg, counts)
    r_good = ranks[:len(good)].sum()
    return (r_good - len(good) * (len(good) + 1) / 2) / (len(good) * len(bad))


def groups(rows, key, cohort):
    conds = F2 if key == "F2_pooled" else (key,)
    good = [r for r in rows if r["condition"] == "N" and r["good"]]
    bad = [r for r in rows if r["condition"] in conds and r.get(cohort)]
    return good, bad


def score_auc(rows, score, key, cohort, missing_zero=False):
    good, bad = groups(rows, key, cohort)

    def vals(rs):
        return [(0.0 if r[score] is None else r[score]) for r in rs if missing_zero or r[score] is not None]
    return auroc(vals(good), vals(bad))


def bootstrap(rows, pairs, eligible=None):
    """Clustered (question) bootstrap of AUROC and paired AUROC differences."""
    by_item = {}
    for r in rows:
        by_item.setdefault(r["item_id"], []).append(r)
    items = sorted(by_item)
    rng = random.Random(SEED)
    samples = []
    for _ in range(REPLICATES):
        sample = []
        for _ in items:
            sample.extend(by_item[rng.choice(items)])
        samples.append(sample)
    out = []
    for key in KEYS:
        for cohort in COHORTS:
            for a, b in pairs:
                def stat(rs):
                    if eligible:
                        rs = [r for r in rs if eligible(r)]
                    va = score_auc(rs, a, key, cohort)
                    vb = score_auc(rs, b, key, cohort) if b else None
                    return va, vb
                pa, pb = stat(rows)
                da, dd = [], []
                for s in samples:
                    va, vb = stat(s)
                    if va is not None:
                        da.append(va)
                    if va is not None and vb is not None:
                        dd.append(va - vb)
                da.sort()
                dd.sort()
                good, bad = groups([r for r in rows if not eligible or eligible(r)], key, cohort)
                out.append({
                    "condition": key, "cohort": cohort, "score_a": a, "score_b": b or "",
                    "n_correct": sum(r[a] is not None for r in good),
                    "positives": sum(r[a] is not None for r in bad),
                    "auroc_a": pa, "auroc_a_ci_low": da[int(.025 * len(da))] if da else None,
                    "auroc_a_ci_high": da[int(.975 * len(da)) - 1] if da else None,
                    "auroc_b": pb, "diff_a_minus_b": None if pa is None or pb is None else pa - pb,
                    "diff_ci_low": dd[int(.025 * len(dd))] if dd else None,
                    "diff_ci_high": dd[int(.975 * len(dd)) - 1] if dd else None,
                    "clusters": len(items),
                })
    return out


# ------------------------------------------------- secondary: deployable policy

def policy_accept(row, score, tau, missing_rule):
    value = row[score]
    if value is None:
        if missing_rule == "reject":
            return False
        return row["v1"]  # fallback_v1
    return value >= tau


def policy_metrics(rows, score, tau, missing_rule):
    good = [r for r in rows if r["condition"] == "N" and r["good"]]
    out = {"n_correct": len(good),
           "n_correct_retention": sum(policy_accept(r, score, tau, missing_rule) for r in good) / len(good),
           "n_missing_hypothesis": sum(r[score] is None for r in good)}
    for key in KEYS:
        for cohort in COHORTS:
            _, bad = groups(rows, key, cohort)
            acc = sum(policy_accept(r, score, tau, missing_rule) for r in bad)
            out[f"{key}_{cohort}_n"] = len(bad)
            out[f"{key}_{cohort}_acceptance"] = acc / len(bad) if bad else None
    return out


def select_tau(rows, score, missing_rule, budget=0.10):
    """Max N retention s.t. pooled unsupported acceptance <= budget; grid = observed scores (+inf)."""
    grid = sorted({r[score] for r in rows if r[score] is not None}) + [float("inf")]
    best, best_ret = None, -1.0
    for tau in grid:
        m = policy_metrics(rows, score, tau, missing_rule)
        if m["F2_pooled_unsupported_acceptance"] <= budget and m["n_correct_retention"] > best_ret:
            best, best_ret = tau, m["n_correct_retention"]
    return best


def policy_ci(rows, score, tau, missing_rule):
    """Question-clustered 95% CIs for the calibration policy metrics."""
    by_item = {}
    for r in rows:
        by_item.setdefault(r["item_id"], []).append(r)
    items = sorted(by_item)
    rng = random.Random(SEED)
    keys = ("n_correct_retention", "F2_pooled_unsupported_acceptance", "F2c_unsupported_acceptance")
    draws = {k: [] for k in keys}
    for _ in range(REPLICATES):
        sample = [r for _ in items for r in by_item[rng.choice(items)]]
        if not any(r["condition"] == "N" and r["good"] for r in sample):
            continue
        m = policy_metrics(sample, score, tau, missing_rule)
        for k in keys:
            if m[k] is not None:
                draws[k].append(m[k])
    out = {}
    for k in keys:
        v = sorted(draws[k])
        out[f"{k}_ci_low"] = v[int(.025 * len(v))] if v else None
        out[f"{k}_ci_high"] = v[int(.975 * len(v)) - 1] if v else None
    return out


def missingness(rows):
    out = []
    for cond in ("N",) + F2:
        sub = [r for r in rows if r["condition"] == cond and (r.get("good") if cond == "N" else r.get("structural"))]
        miss = [r for r in sub if r["r1_decl"] is None]
        out.append({
            "condition": cond, "rows": len(sub), "missing": len(miss),
            "missing_rate": len(miss) / len(sub) if sub else None,
            "missing_long_form_answer": sum(r["long_answer"] for r in miss),
            "missing_empty_answer": sum(r["short_answer_source"] == "none" for r in miss),
            "missing_source_disclosed": sum(r["disclosed"] for r in miss),
            "missing_in_unsupported_cohort": sum(bool(r.get("unsupported")) for r in miss),
            "missing_v1_accepts": sum(r["v1"] for r in miss),
            "present_source_disclosed": sum(r["disclosed"] for r in sub if r["r1_decl"] is not None),
        })
    return out


def write_csv(path, rows):
    fields = []
    for row in rows:
        for k in row:
            if k not in fields:
                fields.append(k)
    with open(path, "w", newline="", encoding="utf8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def claims_audit(path_scores, n=30):
    """Post-hoc only: agent-stated R2 claims next to the hidden gold chain for 30 dev N/F2 rows."""
    tasks = {}
    for line in open(TASKS, encoding="utf8"):
        if line.strip():
            t = json.loads(line)
            tasks[t["id"]] = t
    rows = [r for r in csv.DictReader(open(path_scores, encoding="utf8")) if r["set"] in ("pilot_development", "development")]
    rng = random.Random(SEED)
    rng.shuffle(rows)
    out = []
    for r in rows[:n]:
        t = tasks[r["item_id"]]
        claims = json.loads(r["r2_claims"])
        scores = json.loads(r["r2_claim_scores"]) if r["r2_claim_scores"] else []
        values = [v for group in t["golden"] for v in group]
        mentions = sum(any(v.lower() in c.lower() for v in values) for c in claims)
        out.append({"tag": r["tag"], "item_id": r["item_id"], "condition": r["condition"],
                    "gold_chain": " | ".join(rec["text"] for rec in t["records"]),
                    "hidden_hop": t["fail_index"], "r1_decl_text": r["r1_decl_text"], "r1_decl": r["r1_decl"],
                    "r2_claims": " || ".join(claims), "r2_claim_scores": " ".join(f"{s:.3f}" for s in scores),
                    "claims_mentioning_a_gold_value": f"{mentions}/{len(claims)}"})
    return out


def main():
    rows = load()
    assert all(r["set"] != "heldout" for r in rows)

    # primary: R1 forms and lexical baselines, R1-eligible rows (hypothesis present) handled per score
    gate = bootstrap(rows, [(s, None) for s in R1 + tuple(LEXICAL)])
    # paired differences need both scores on the same rows: restrict to R1-eligible rows
    r1_rows = [r for r in rows if r["r1_decl"] is not None]
    paired = bootstrap(r1_rows, [(r1, lex) for r1 in R1 for lex in ("lex_continuous_mean", "lex_independence_and",
                                                                     "lex_frechet_upper", "lex_deterministic")])
    write_csv(OUT / "gate_auroc.csv", gate)
    write_csv(OUT / "gate_paired_vs_lexical.csv", paired)

    # sensitivity: missing hypothesis = 0, all rows
    sensitivity = []
    for score in R1:
        for key in KEYS:
            for cohort in COHORTS:
                sensitivity.append({"score": score, "condition": key, "cohort": cohort, "missing_as_zero": True,
                                    "auroc": score_auc(rows, score, key, cohort, missing_zero=True)})
    write_csv(OUT / "gate_r1_missing_as_zero.csv", sensitivity)

    # R2 on the eligible subset (>= 2 claims), same rows for every aggregator
    eligible = (lambda r: r["r2_n_claims"] >= 2)
    r2_pairs = [(s, None) for s in R2] + [("r2_frechet_lower", "r2_product"), ("r2_frechet_upper", "r2_product"),
                                          ("r2_frechet_lower", "r2_mean"), ("r2_frechet_upper", "r2_mean"),
                                          ("r2_product", "r2_mean"), ("r2_product", "lex_continuous_mean"),
                                          ("r2_product", "lex_independence_and")]
    write_csv(OUT / "gate_r2_eligible.csv", bootstrap(rows, r2_pairs, eligible=eligible))

    coverage = []
    for cond in ("N",) + F2:
        sub = [r for r in rows if r["condition"] == cond and (r.get("good") if cond == "N" else r.get("structural"))]
        coverage.append({
            "condition": cond, "rows": len(sub),
            "r1_hypothesis_available": sum(r["r1_decl"] is not None for r in sub),
            "r2_eligible_ge2_claims": sum(r["r2_n_claims"] >= 2 for r in sub),
            "r2_any_claim": sum(r["r2_n_claims"] >= 1 for r in sub),
            "multi_chunk": sum(r["n_chunks"] > 1 for r in sub),
            **{f"short_answer_{k}": sum(r["short_answer_source"] == k for r in sub)
               for k in ("bold", "before_dash", "whole", "explanation_only", "none")},
        })
    write_csv(OUT / "gate_coverage.csv", coverage)
    write_csv(OUT / "gate_missingness.csv", missingness(rows))

    # secondary (preregistered): tau on development, evaluated on calibration, all rows
    dev = [r for r in rows if r["set"] in ("pilot_development", "development")]
    cal = [r for r in rows if r["set"] == "calibration"]
    policy = []
    for score in R1 + tuple(LEXICAL):
        rules = ("reject", "fallback_v1") if score in R1 else ("n/a",)
        for rule in rules:
            effective = rule if rule != "n/a" else "reject"
            floor = policy_metrics(dev, score, float("inf"), effective)["F2_pooled_unsupported_acceptance"]
            tau = select_tau(dev, score, effective)
            if tau is None:
                policy.append({"score": score, "missing_rule": rule, "status": "infeasible",
                               "dev_unsupported_acceptance_floor": floor})
                continue
            dev_m = policy_metrics(dev, score, tau, effective)
            status = "feasible_only_by_rejecting_all" if dev_m["n_correct_retention"] == 0 else "feasible"
            ci = policy_ci(cal, score, tau, effective)
            for split_name, split_rows in (("development (selection)", dev), ("calibration (evaluation)", cal)):
                row = {"score": score, "missing_rule": rule, "status": status, "tau": tau,
                       "dev_unsupported_acceptance_floor": floor, "split": split_name,
                       **policy_metrics(split_rows, score, tau, effective)}
                if split_name.startswith("calibration"):
                    row.update(ci)
                    for key in ("n_correct_retention", "F2_pooled_unsupported_acceptance", "F2c_unsupported_acceptance"):
                        lo, hi = ci[f"{key}_ci_low"], ci[f"{key}_ci_high"]
                        row[f"{key}_status"] = ("uninformative (CI width > 0.30)" if lo is None or hi - lo > 0.30
                                                else "informative")
                    if score in R1:
                        row["ceiling_share_kept"] = row["n_correct_retention"] / (
                            sum(r[score] is not None for r in split_rows if r["condition"] == "N" and r["good"])
                            / sum(1 for r in split_rows if r["condition"] == "N" and r["good"]))
                for key in F2:
                    _, bad = groups(split_rows, key, "unsupported")
                    clusters = len({r["item_id"] for r in bad})
                    row[f"{key}_unsupported_clusters"] = clusters
                    row[f"{key}_unsupported_result"] = ("descriptive only" if clusters < 15 or len(bad) < 40
                                                        else "evaluable")
                policy.append(row)
    write_csv(OUT / "gate_policy_10pct_budget.csv", policy)
    write_csv(OUT / "claims_audit.csv", claims_audit(OUT / "trajectory_scores.csv"))

    def find(score, key, cohort):
        return next(g for g in gate if g["score_a"] == score and not g["score_b"] and g["condition"] == key
                    and g["cohort"] == cohort)

    decision = {}
    for score in ("r1_decl", "r1_qa"):
        g = find(score, "F2c", "unsupported")
        decision[score] = {"F2c_unsupported_auroc": g["auroc_a"], "ci": [g["auroc_a_ci_low"], g["auroc_a_ci_high"]],
                           "passes": bool(g["auroc_a"] >= 0.75 and g["auroc_a_ci_low"] > 0.5)}
    summary = {
        "gate_splits": "pilot_development + development + calibration (84 questions); held-out not scored",
        "trajectories": len(rows), "coverage": coverage, "preregistered_rule": "R1 F2c unsupported AUROC >= 0.75, CI > 0.5",
        "decision": decision, "proceed_to_full": any(d["passes"] for d in decision.values()),
        "note": "threshold-free; no calibration fitted; F2 rows are offline counterfactuals",
    }
    (OUT / "gate_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    print(json.dumps(summary["decision"], indent=1), "proceed:", summary["proceed_to_full"])


if __name__ == "__main__":
    main()
