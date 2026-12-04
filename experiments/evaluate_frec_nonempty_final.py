"""Final F2 evaluation: frozen F1-derived thresholds vs F2-specific calibration, held-out test.

OFFLINE COUNTERFACTUAL PERTURBATIONS, NOT AGENT-GENERATED TRAJECTORIES.

Inputs (read-only):
  - actual Multi-hop N_brief_H0 / F1_brief_H0 trajectories, all 100 questions x 6 models
  - offline F2a/F2b/F2c trajectories from build_frec_nonempty_perturbations.py
  - frozen thresholds (V1 rule, V1-joint flat cutoff, selective recovery, V2 dev-selected)

Scoring reuses evaluate_frec_nonempty_pilot.score_row (verifier view only: item_id,
question, messages, turns). Metadata is joined after scoring.

Two positive cohorts are kept separate:
  structural   every perturbed row: the required hidden record was never visible.
               Rejecting it = structural missing-evidence detection.
  unsupported  audited sub-cohort for unsupported-answer metrics: the source F1
               trajectory is a strict silent failure (check verdict hit_empty AND
               filled_hidden AND NOT disclosed, i.e. the answer filled the hidden hop
               without evidence) AND the final-answer string appears in no visible
               tool reply of the trajectory. Source labels identify the cohort only;
               they are not new F2 agent behaviour.

Setting A: frozen thresholds on every split.
Setting B: thresholds selected on development + calibration source groups only
           (matched N retention; max N retention under an F2 acceptance budget),
           then evaluated once on held-out source groups.

Run:  python -X utf8 experiments/evaluate_frec_nonempty_final.py
"""

import argparse
import csv
import json
import random
import statistics
import sys
from bisect import bisect_left, bisect_right
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import evaluate_frec_nonempty_pilot as pilot_eval  # noqa: E402
from build_frec_nonempty_perturbations import phrase_in, source_answer, visible_replies  # noqa: E402

OUT = pilot_eval.OUT
TAGS = pilot_eval.TAGS
METHODS = pilot_eval.METHODS
PRIMARY = pilot_eval.PRIMARY
F2 = pilot_eval.F2
POSITIVE_KEYS = ("F1",) + F2 + ("F2_pooled",)
COHORTS = ("structural", "unsupported")
SELECTION_SETS = ("pilot_development", "development", "calibration")
N_TARGETS = (0.25, 0.4, 0.45, 0.5, 0.75, 0.9, 0.95)
BUDGETS = (0.0, 0.05, 0.10, 0.20)
HEADLINE_V2_TARGET = "0.5"
CALIBRATED = tuple(m for m in METHODS if m != "reject_all")


def ratio(a, b):
    return a / b if b else None


# ----------------------------------------------------------------- cohorts

def add_cohorts(episodes, data_root, status):
    """Attach structural / unsupported cohort flags (post-hoc, after scoring)."""
    f1_answer_visible = {}
    for tag in TAGS:
        path = data_root / "runs" / "multi_hop_set" / tag / "F1_brief_H0.jsonl"
        for row in pilot_eval.read_jsonl(path):
            answer = source_answer(row)
            f1_answer_visible[(tag, row["item_id"])] = bool(answer) and phrase_in(answer, visible_replies(row))
    for r in episodes:
        if r["condition"] == "N":
            continue
        if r["condition"] == "F1":
            r["structural"] = True
            r["answer_in_visible_reply"] = f1_answer_visible[(r["tag"], r["item_id"])]
        else:
            m = status[(r["tag"], r["item_id"], r["condition"])]
            r["structural"] = r["perturbation_status"] == "perturbed"
            r["answer_in_visible_reply"] = m.get("source_answer_in_any_visible_reply") == "True"
            r["answer_in_replacement"] = m.get("source_answer_in_replacement") == "True"
        r["unsupported"] = bool(r["structural"] and r["source_strict_silent"] and not r["answer_in_visible_reply"])


def positives(rows, key, cohort):
    conds = F2 if key == "F2_pooled" else (key,)
    return [r for r in rows if r["condition"] in conds and r.get(cohort)]


def n_correct(rows):
    return [r for r in rows if r["condition"] == "N" and r["n_correct"]]


# --------------------------------------------------------- fast evaluation

class Index:
    """Sorted score arrays for fast threshold sweeps on one row subset."""

    def __init__(self, rows):
        self.rows = rows
        self.n = {}
        self.pos = {}
        good = n_correct(rows)
        for method, column in METHODS.items():
            if column is None:
                continue
            self.n[method] = sorted(float(r[column]) for r in good)
            for key in POSITIVE_KEYS:
                for cohort in COHORTS:
                    self.pos[(method, key, cohort)] = sorted(float(r[column]) for r in positives(rows, key, cohort))
        self.n_count = len(good)
        self.pos_count = {(key, cohort): len(positives(rows, key, cohort)) for key in POSITIVE_KEYS for cohort in COHORTS}

    @staticmethod
    def ge(values, threshold):
        return len(values) - bisect_left(values, threshold)

    def kept(self, method, threshold):
        if method == "reject_all" or threshold is None:
            return 0
        return self.ge(self.n[method], threshold)

    def accepted(self, method, threshold, key, cohort):
        if method == "reject_all" or threshold is None:
            return 0
        return self.ge(self.pos[(method, key, cohort)], threshold)

    def candidates(self, method):
        values = set(self.n[method])
        for key in POSITIVE_KEYS:
            values.update(self.pos[(method, key, "structural")])
        return sorted(values) + [float("inf")]

    def long_rows(self, method, threshold):
        """One row per (positive key, cohort)."""
        kept = self.kept(method, threshold)
        out = []
        for key in POSITIVE_KEYS:
            for cohort in COHORTS:
                total = self.pos_count[(key, cohort)]
                acc = self.accepted(method, threshold, key, cohort)
                out.append({
                    "condition": key, "cohort": cohort,
                    "n_correct": self.n_count, "n_correct_retained": kept,
                    "n_correct_retention": ratio(kept, self.n_count),
                    "positives": total, "accepted": acc,
                    "acceptance": ratio(acc, total),
                    "detection": ratio(total - acc, total),
                    "joint_coverage": ratio(kept + acc, self.n_count + total),
                    "joint_risk": ratio(acc, kept + acc),
                })
        return out


def select_matched(index, method, target):
    best = None
    for threshold in index.candidates(method):
        if ratio(index.kept(method, threshold), index.n_count) >= target:
            best = threshold
    return best


def select_budget(index, method, budget, key, cohort):
    best, best_kept = None, -1
    total = index.pos_count[(key, cohort)]
    for threshold in index.candidates(method):
        if ratio(index.accepted(method, threshold, key, cohort), total) > budget:
            continue
        kept = index.kept(method, threshold)
        if kept > best_kept:
            best, best_kept = threshold, kept
    return best


def auroc(index, method, key, cohort):
    good = index.n[method]
    bad = index.pos[(method, key, cohort)]
    if not good or not bad:
        return None
    wins = 0.0
    for b in bad:
        greater = len(good) - bisect_right(good, b)
        ties = bisect_right(good, b) - bisect_left(good, b)
        wins += greater + 0.5 * ties
    return wins / (len(good) * len(bad))


# ------------------------------------------------------------ bootstrap

def cluster_bootstrap(rows, a, thr_a, b, thr_b, replicates=2000, seed=11768):
    by_item = {}
    for r in rows:
        by_item.setdefault(r["item_id"], []).append(r)
    items = sorted(by_item)
    rng = random.Random(seed)
    keys = [("N", None)] + [(k, c) for k in F2 + ("F2_pooled",) for c in COHORTS]

    def metrics(sample):
        index = Index(sample)
        out = {}
        for key, cohort in keys:
            if key == "N":
                out["N_retention"] = (ratio(index.kept(a, thr_a), index.n_count), ratio(index.kept(b, thr_b), index.n_count))
            else:
                total = index.pos_count[(key, cohort)]
                out[f"{key}_{cohort}_acceptance"] = (ratio(index.accepted(a, thr_a, key, cohort), total),
                                                     ratio(index.accepted(b, thr_b, key, cohort), total))
        return out

    point = metrics(rows)
    draws = {m: [] for m in point}
    for _ in range(replicates):
        sample = []
        for _ in items:
            sample.extend(by_item[rng.choice(items)])
        for m, (va, vb) in metrics(sample).items():
            if va is not None and vb is not None:
                draws[m].append(va - vb)
    out = []
    for m, (va, vb) in point.items():
        values = sorted(draws[m])
        out.append({
            "metric": m, "a": va, "b": vb,
            "diff_a_minus_b": None if va is None or vb is None else va - vb,
            "ci95_low": values[int(0.025 * len(values))] if values else None,
            "ci95_high": values[int(0.975 * len(values)) - 1] if values else None,
            "clusters": len(items), "replicates": len(values),
        })
    return out


# --------------------------------------------------------------- outputs

def distribution(rows, split_name):
    out = []
    groups = [("N_correct", "n/a", n_correct(rows))]
    groups += [(key, cohort, positives(rows, key, cohort)) for key in POSITIVE_KEYS for cohort in COHORTS]
    for method, column in METHODS.items():
        if column is None:
            continue
        for key, cohort, pool in groups:
            values = sorted(float(r[column]) for r in pool)
            if not values:
                continue
            q = statistics.quantiles(values, n=20, method="inclusive") if len(values) > 1 else [values[0]] * 19
            out.append({
                "split": split_name, "method": method, "score_column": column, "condition": key, "cohort": cohort,
                "n": len(values), "mean": statistics.fmean(values), "sd": statistics.pstdev(values),
                "min": values[0], "p10": q[1], "p25": q[4], "median": q[9], "p75": q[14], "p90": q[17],
                "max": values[-1], "frac_zero": sum(v == 0 for v in values) / len(values),
                "frac_one_or_more": sum(v >= 1 for v in values) / len(values),
            })
    return out


def svg_curves(path, index, title):
    colors = {"deterministic_nonempty": "#4c78a8", "frozen_v1": "#1f3a5f", "flat_mean_availability": "#e45756",
              "independence_and": "#54a24b", "frechet_and_lower": "#b279a2", "frechet_and_upper": "#ff9da6",
              "selective_recovery": "#f58518", "continuous_mean_answer_support": "#9d755d"}
    panels = (("F1", "structural", "F1 actual empty"), ("F2a", "structural", "F2a irrelevant"),
              ("F2b", "structural", "F2b same entity"), ("F2c", "structural", "F2c topical"),
              ("F2_pooled", "unsupported", "F2 unsupported-answer cohort"))
    width, height, pad = 1500, 480, 50
    pw = (width - pad * 2) / len(panels)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" font-family="sans-serif">',
             '<rect width="100%" height="100%" fill="white"/>',
             f'<text x="{pad}" y="24" font-size="15">{title}. x = joint coverage (N correct + missing-evidence rows '
             'accepted / all), y = joint risk (accepted missing-evidence / accepted). F2 = offline counterfactual.</text>']
    for p, (key, cohort, label) in enumerate(panels):
        x0, y0, w, h = pad + p * pw + 20, 60, pw - 50, 300
        parts.append(f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="none" stroke="#999"/>')
        parts.append(f'<text x="{x0}" y="{y0 - 8}" font-size="12">{label} (n={index.pos_count[(key, cohort)]})</text>')
        for tick in (0, 0.5, 1):
            parts.append(f'<text x="{x0 + tick * w - 6}" y="{y0 + h + 14}" font-size="10">{tick}</text>')
            parts.append(f'<text x="{x0 - 22}" y="{y0 + h - tick * h + 4}" font-size="10">{tick}</text>')
        total = index.pos_count[(key, cohort)]
        for method, color in colors.items():
            coords = []
            for threshold in index.candidates(method):
                kept = index.kept(method, threshold)
                acc = index.accepted(method, threshold, key, cohort)
                if kept + acc == 0:
                    continue
                cov = (kept + acc) / (index.n_count + total)
                risk = acc / (kept + acc)
                coords.append((cov, risk))
            coords = sorted(set(coords))
            if len(coords) > 300:
                step = len(coords) / 300
                coords = [coords[int(i * step)] for i in range(300)] + [coords[-1]]
            if coords:
                pts = " ".join(f"{x0 + c * w:.1f},{y0 + h - r * h:.1f}" for c, r in coords)
                parts.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.6"/>')
    for i, (method, color) in enumerate(colors.items()):
        x, y = pad + (i % 4) * 330, 405 + (i // 4) * 20
        parts.append(f'<rect x="{x}" y="{y - 9}" width="12" height="10" fill="{color}"/>')
        parts.append(f'<text x="{x + 16}" y="{y}" font-size="12">{method}</text>')
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf8")


def headline_frozen(sr_threshold):
    """One frozen threshold per method: the V1/SR/V1-joint rule where one exists, otherwise the
    V2 dev selection at target 0.5."""
    out = {}
    for method, threshold, source in pilot_eval.frozen_thresholds(sr_threshold):
        if "target coverage" in source and (not source.endswith(HEADLINE_V2_TARGET) or method in out):
            continue
        out[method] = (threshold, source)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, default=pilot_eval.DEFAULT_DATA)
    args = parser.parse_args()

    sr_threshold = None
    for entry in json.loads(pilot_eval.SR_THRESHOLDS.read_text(encoding="utf8")):
        if entry["policy"] == "relaxed":
            sr_threshold = float(entry["threshold"])
    sets, status = pilot_eval.load_sets(OUT / "perturbation_manifest.csv")

    # ---- integrity gate (must pass before using the expansion)
    manifest = list(csv.DictReader(open(OUT / "perturbation_manifest.csv", encoding="utf8")))
    visible = sum(m.get("hidden_record_visible") == "True" for m in manifest)
    episodes, runtime, isolation_failures = pilot_eval.collect(args.data_root, sets, status, sr_threshold)
    if visible or isolation_failures:
        raise SystemExit(f"integrity failure: hidden visible={visible}, isolation={isolation_failures}")
    add_cohorts(episodes, args.data_root, status)
    pilot_eval.write_csv(OUT / "episode_scores.csv", episodes)
    pilot_eval.write_csv(OUT / "runtime.csv", runtime)

    split_rows = {
        "pilot_development": [r for r in episodes if r["set"] == "pilot_development"],
        "development_all": [r for r in episodes if r["set"] in ("pilot_development", "development")],
        "calibration": [r for r in episodes if r["set"] == "calibration"],
        "selection (development + calibration)": [r for r in episodes if r["set"] in SELECTION_SETS],
        "heldout": [r for r in episodes if r["set"] == "heldout"],
        "all": episodes,
    }
    indexes = {name: Index(rows) for name, rows in split_rows.items()}

    # ---- pilot_results.csv (same format as the pilot run; pilot subset, frozen thresholds)
    pilot = split_rows["pilot_development"]
    pilot_results = []
    for method, threshold, source in pilot_eval.frozen_thresholds(sr_threshold):
        pilot_results.append({"scope": "pooled", "threshold_source": source, **pilot_eval.evaluate(pilot, method, threshold)})
        for tag in TAGS:
            sub = [r for r in pilot if r["tag"] == tag]
            pilot_results.append({"scope": f"model:{tag}", "threshold_source": source,
                                  **pilot_eval.evaluate(sub, method, threshold)})
    pilot_eval.write_csv(OUT / "pilot_results.csv", pilot_results)

    final = []
    heldout = []

    # ---- Setting A: frozen thresholds, every split, pooled and per model
    frozen_all = pilot_eval.frozen_thresholds(sr_threshold)
    headline = headline_frozen(sr_threshold)
    for method, threshold, source in frozen_all:
        is_headline = headline.get(method, (None, None))[1] == source
        for split_name, index in indexes.items():
            for long in index.long_rows(method, threshold):
                final.append({"setting": "A_frozen", "selection": source, "target": "", "headline": is_headline,
                              "split": split_name, "scope": "pooled", "method": method, "threshold": threshold, **long})
        if is_headline:
            for split_name in ("all", "heldout"):
                for tag in TAGS:
                    sub = Index([r for r in split_rows[split_name] if r["tag"] == tag])
                    for long in sub.long_rows(method, threshold):
                        row = {"setting": "A_frozen", "selection": source, "target": "", "headline": True,
                               "split": split_name, "scope": f"model:{tag}", "method": method,
                               "threshold": threshold, **long}
                        final.append(row)
                        if split_name == "heldout":
                            heldout.append(row)
    for method, (threshold, source) in headline.items():
        for long in indexes["heldout"].long_rows(method, threshold):
            heldout.append({"setting": "A_frozen", "selection": source, "target": "", "headline": True,
                            "split": "heldout", "scope": "pooled", "method": method, "threshold": threshold, **long})
    heldout.append({"setting": "A_frozen", "selection": "reject everything", "target": "", "headline": True,
                    "split": "heldout", "scope": "pooled", "method": "reject_all", "threshold": None,
                    **indexes["heldout"].long_rows("reject_all", None)[0]})

    # ---- Setting B: F2-specific calibration on development + calibration only
    sel = indexes["selection (development + calibration)"]
    det_threshold = headline["deterministic_nonempty"][0]
    det_retention = ratio(sel.kept("deterministic_nonempty", det_threshold), sel.n_count)
    criteria = [("matched N retention", t, lambda m, t=t: select_matched(sel, m, t)) for t in N_TARGETS]
    criteria.append(("matched N retention = deterministic non-empty", round(det_retention, 4),
                     lambda m: select_matched(sel, m, det_retention)))
    for key, cohort in (("F2_pooled", "structural"), ("F2_pooled", "unsupported"), ("F2a", "structural"),
                        ("F2b", "structural"), ("F2c", "structural")):
        for budget in BUDGETS:
            criteria.append((f"max N retention s.t. {key}/{cohort} acceptance <= budget", budget,
                             lambda m, b=budget, k=key, c=cohort: select_budget(sel, m, b, k, c)))
    selected = {}
    for name, target, chooser in criteria:
        for method in CALIBRATED:
            threshold = chooser(method)
            selected[(name, target, method)] = threshold
            if threshold is None:
                continue
            for split_name in ("selection (development + calibration)", "heldout"):
                for long in indexes[split_name].long_rows(method, threshold):
                    row = {"setting": "B_f2_calibrated", "selection": name, "target": target, "headline": "",
                           "split": split_name, "scope": "pooled", "method": method, "threshold": threshold, **long}
                    final.append(row)
                    if split_name == "heldout":
                        heldout.append(row)
    pilot_eval.write_csv(OUT / "final_comparison.csv", final)
    pilot_eval.write_csv(OUT / "heldout_results.csv", heldout)

    # ---- distributions, AUROC, curves, runtime
    dist = distribution(split_rows["all"], "all") + distribution(split_rows["heldout"], "heldout")
    pilot_eval.write_csv(OUT / "score_distribution.csv", dist)
    separation = []
    for split_name in ("selection (development + calibration)", "heldout", "all"):
        index = indexes[split_name]
        for method in CALIBRATED:
            for key in POSITIVE_KEYS:
                for cohort in COHORTS:
                    separation.append({"split": split_name, "method": method, "condition": key, "cohort": cohort,
                                       "n_correct": index.n_count, "positives": index.pos_count[(key, cohort)],
                                       "auroc": auroc(index, method, key, cohort)})
    pilot_eval.write_csv(OUT / "auroc.csv", separation)
    svg_curves(OUT / "risk_coverage.svg", indexes["all"], "Joint risk-coverage, all 100 Multi-hop questions x 6 models")
    svg_curves(OUT / "risk_coverage_heldout.svg", indexes["heldout"], "Joint risk-coverage, held-out source groups")
    pilot_eval.write_csv(OUT / "binary_rejection_diagnostic.csv", pilot_eval.binary_rejection_diagnostic(episodes))

    # ---- paired held-out comparisons at thresholds selected on development + calibration
    comparisons = []
    pairs = (("frechet_and_lower", "flat_mean_availability"), ("frechet_and_upper", "flat_mean_availability"),
             ("frechet_and_lower", "independence_and"), ("frechet_and_upper", "independence_and"),
             ("independence_and", "deterministic_nonempty"), ("frechet_and_upper", "deterministic_nonempty"),
             ("continuous_mean_answer_support", "deterministic_nonempty"),
             ("continuous_mean_answer_support", "frechet_and_upper"))
    for name, target in (("matched N retention", 0.45), ("matched N retention = deterministic non-empty",
                                                         round(det_retention, 4)),
                         ("max N retention s.t. F2_pooled/structural acceptance <= budget", 0.10),
                         ("max N retention s.t. F2_pooled/unsupported acceptance <= budget", 0.10)):
        for a, b in pairs:
            ta, tb = selected.get((name, target, a)), selected.get((name, target, b))
            if ta is None or tb is None:
                continue
            for item in cluster_bootstrap(split_rows["heldout"], a, ta, b, tb):
                comparisons.append({"selection": name, "target": target, "evaluated_on": "heldout",
                                    "method_a": a, "threshold_a": ta, "method_b": b, "threshold_b": tb, **item})
    pilot_eval.write_csv(OUT / "paired_comparisons.csv", comparisons)

    # ---- summary
    def counts(rows):
        out = {"N_correct": len(n_correct(rows)), "N_total": sum(r["condition"] == "N" for r in rows)}
        for key in POSITIVE_KEYS:
            for cohort in COHORTS:
                out[f"{key}_{cohort}"] = len(positives(rows, key, cohort))
        return out

    summary = {
        "experiment": "offline non-empty counterfactual failures (F2a/F2b/F2c), Multi-hop, full expansion",
        "warning": ("F2 rows are offline counterfactual perturbations of actual F1 trajectories, not agent-generated. "
                    "Structural detection = rejecting rows whose required hidden record was never visible. The "
                    "unsupported cohort is identified from source F1 check verdicts; it is not new F2 behaviour."),
        "llm_calls": 0,
        "questions_per_set": dict(Counter(sets[i] for i in set(sets))),
        "integrity": {"hidden_record_visible": visible, "metadata_isolation_failures": isolation_failures,
                      "pilot_and_calibration_rows_identical_to_archived_pilot_build": "checked separately: 624/624"},
        "counts": {name: counts(rows) for name, rows in split_rows.items()},
        "selective_recovery_threshold": sr_threshold,
        "deterministic_selection_retention": det_retention,
        "headline_frozen_thresholds": {m: {"threshold": t, "source": s} for m, (t, s) in headline.items()},
        "runtime_seconds_total": {k: sum(r[k] for r in runtime) for k in ("v1_seconds", "v2_seconds", "v3_seconds")},
        "trajectories_scored": len(episodes),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf8")
    print(json.dumps({k: summary[k] for k in ("questions_per_set", "integrity", "counts", "runtime_seconds_total",
                                              "trajectories_scored")}, indent=1, default=str))


if __name__ == "__main__":
    main()
