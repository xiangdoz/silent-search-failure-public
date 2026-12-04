"""Final statistical corrections from cached scores only (no inference, no tuning).

1. Paired held-out AUROC differences on identical rows (R1 complete cases):
   R1 declarative vs lexical continuous mean; R1 QA vs lexical continuous mean;
   V1 AND R1 (decl, QA) vs V1 AND lexical continuous mean (pure-entailment effect under the same V1 gate).
2. Claim-count confound: within-stratum AUROC (2, 3, >=4 claims) for R2 product, minimum,
   mean and Frechet lower, with counts; paired minimum-vs-product only where a stratum has
   >= 15 N correct, >= 15 positives and >= 8 question clusters.

Outputs (runs/frec_entailment/): corrections_paired_auroc.csv, claim_count_strata.csv

Run:  .venv/Scripts/python -X utf8 experiments/evaluate_frec_entailment_corrections.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import evaluate_frec_entailment_gate as G  # noqa: E402

OUT = G.OUT
STRATA = (("2 claims", lambda n: n == 2), ("3 claims", lambda n: n == 3), (">=4 claims", lambda n: n >= 4))
AGGS = ("r2_product", "r2_min", "r2_mean", "r2_frechet_lower")
MIN_ROWS, MIN_CLUSTERS = 15, 8


def add_v1_lexical(rows):
    for r in rows:
        r["v1_and_lex_mean"] = r["lex_continuous_mean"] if r["v1"] else 0.0
    return rows


def main():
    splits = {"heldout": add_v1_lexical(G.load(OUT / "heldout_trajectory_scores.csv")),
              "development+calibration": add_v1_lexical(G.load())}

    paired = []
    pairs = [("r1_decl", "lex_continuous_mean"), ("r1_qa", "lex_continuous_mean"),
             ("v1_and_r1_decl", "v1_and_lex_mean"), ("v1_and_r1_qa", "v1_and_lex_mean"),
             ("v1_and_lex_mean", "lex_continuous_mean")]
    for split, rows in splits.items():
        cc = [r for r in rows if r["r1_decl"] is not None]
        for item in G.bootstrap(cc, pairs):
            if item["cohort"] == "unsupported" and item["condition"] in ("F2c", "F2_pooled"):
                paired.append({"split": split, "rows": "R1 complete cases (identical for a and b)", **item})
    G.write_csv(OUT / "corrections_paired_auroc.csv", paired)

    strata = []
    for split, rows in splits.items():
        for name, test in STRATA:
            sub = [r for r in rows if r["r2_n_claims"] >= 2 and test(r["r2_n_claims"])]
            for cohort in ("unsupported", "structural"):
                good, bad = G.groups(sub, "F2_pooled", cohort)
                n_clusters = len({r["item_id"] for r in good + bad})
                base = {"split": split, "stratum": name, "condition": "F2_pooled", "cohort": cohort,
                        "n_correct": len(good), "positives": len(bad), "clusters": n_clusters}
                for agg in AGGS:
                    strata.append({**base, "comparison": agg, "auroc": G.score_auc(sub, agg, "F2_pooled", cohort)})
                enough = len(good) >= MIN_ROWS and len(bad) >= MIN_ROWS and n_clusters >= MIN_CLUSTERS
                if enough:
                    item = next(i for i in G.bootstrap(sub, [("r2_min", "r2_product")])
                                if i["condition"] == "F2_pooled" and i["cohort"] == cohort)
                    strata.append({**base, "comparison": "r2_min - r2_product (paired)",
                                   "auroc": item["diff_a_minus_b"], "ci_low": item["diff_ci_low"],
                                   "ci_high": item["diff_ci_high"]})
                else:
                    strata.append({**base, "comparison": "r2_min - r2_product (paired)",
                                   "note": f"not computed: below {MIN_ROWS} rows per group or {MIN_CLUSTERS} clusters"})
    G.write_csv(OUT / "claim_count_strata.csv", strata)
    print(f"wrote {len(paired)} paired rows, {len(strata)} stratum rows")


if __name__ == "__main__":
    main()
