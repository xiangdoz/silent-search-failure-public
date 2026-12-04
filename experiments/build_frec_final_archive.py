"""Build the compact, committable FREC reproducibility archive under results/frec_final/.

Copies small result tables, reports and figures out of the gitignored runs/ tree, derives compact
pooled tables from large CSVs, and writes MANIFEST.md with SHA-256 hashes of every archived file,
the source code and the MiniCheck checkpoint.

Excluded on purpose: pair caches, per-trajectory score files, perturbed trajectories, the distractor
audit (dataset record text), claim audits / high-score inspections that contain gold chains or hidden
records, model weights and the virtual environment.

Run:  python -X utf8 experiments/build_frec_final_archive.py
"""

import csv
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
DEST = ROOT / "results" / "frec_final"
CRLF, LF = bytes([13, 10]), bytes([10])
MODEL_DIR = Path.home() / ".cache" / "huggingface" / "hub" / "models--lytang--MiniCheck-Flan-T5-Large" / "snapshots" \
    / "96eafd01cee2d16cf81aaa2fb226b14f422a37b3"

COPY = {
    "entailment": ("frec_entailment", [
        "PREREGISTRATION.md", "README.md", "FINAL_REPORT.md", "frozen_heldout_config.json", "gate_summary.json",
        "heldout_summary.json", "gate_auroc.csv", "gate_paired_vs_lexical.csv", "gate_r2_eligible.csv",
        "gate_policy_10pct_budget.csv", "gate_coverage.csv", "gate_missingness.csv", "gate_r1_missing_as_zero.csv",
        "paired_policy_comparison.csv", "claim_count_diagnostics.csv", "claim_count_strata.csv",
        "dev_r2_threshold_selection.csv", "dev_r2_lexical_vs_entailment.csv", "corrections_paired_auroc.csv",
        "heldout_auroc.csv", "heldout_policy_results.csv", "heldout_r2_comparison.csv",
        "heldout_paired_bootstrap.csv", "heldout_risk_coverage.svg"]),
    "nonempty_f2": ("frec_nonempty_failure", [
        "README.md", "summary.json", "auroc.csv", "paired_comparisons.csv", "pilot_results.csv",
        "score_distribution.csv", "binary_rejection_diagnostic.csv", "runtime.csv", "distractor_availability.csv",
        "risk_coverage.svg", "risk_coverage_heldout.svg"]),
    "horizontal": ("frec_horizontal_comparison_final", [
        "README.md", "comparison_final.csv", "per_model_final.csv", "label_source_sensitivity.csv",
        "selective_recovery_detail.csv", "summary.json", "verifier_runtime.csv", "validation.json"]),
    "selective_recovery": ("frec_selective_recovery", [
        "README.md", "selected_thresholds.json", "heldout_results.csv", "recovery_results.csv"]),
    "v1_joint": ("frec_v1_joint_final", ["README.md", "ablation_table.csv", "risk_coverage.svg"]),
    "v1_judge": ("frec_v1_judge_eval", ["README.md", "summary.json", "per_model.csv", "multihop_judge_summary.json",
                                         "multihop_judge_per_model.csv"]),
}
CODE = [
    "frec/entailment.py", "frec/continuous.py", "frec/graph.py", "frec/real_eval.py", "frec/v2_eval.py",
    "frec/v3_claims.py", "frec/trajectory.py",
    "experiments/build_frec_nonempty_perturbations.py", "experiments/evaluate_frec_nonempty_pilot.py",
    "experiments/evaluate_frec_nonempty_final.py", "experiments/evaluate_frec_horizontal_final.py",
    "experiments/score_frec_entailment.py", "experiments/evaluate_frec_entailment_gate.py",
    "experiments/evaluate_frec_entailment_heldout.py", "experiments/evaluate_frec_entailment_corrections.py",
    "experiments/review_frec_claims_audit.py", "experiments/build_frec_final_archive.py",
    "tests/test_frec_nonempty_perturbations.py", "tests/test_frec_entailment.py",
]


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def compact(src, dest, keep):
    with open(src, encoding="utf8") as handle:
        reader = csv.DictReader(handle)
        rows = [r for r in reader if keep(r)]
        fields = reader.fieldnames
    with open(dest, "w", newline="", encoding="utf8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    for sub, (run, files) in COPY.items():
        (DEST / sub).mkdir(exist_ok=True)
        for name in files:
            shutil.copy2(RUNS / run / name, DEST / sub / name)
    # compact derivatives of large F2 tables: pooled scope only
    f2 = RUNS / "frec_nonempty_failure"
    primary = {"deterministic_nonempty", "frozen_v1", "flat_mean_availability", "independence_and",
               "frechet_and_lower", "frechet_and_upper", "selective_recovery", "continuous_mean_answer_support",
               "reject_all"}
    compact(f2 / "final_comparison.csv", DEST / "nonempty_f2" / "final_comparison_headline.csv",
            lambda r: r["scope"] == "pooled" and r["method"] in primary and (
                (r["setting"] == "A_frozen" and r["headline"] == "True" and r["split"] in ("all", "heldout"))
                or (r["setting"] == "B_f2_calibrated" and r["split"] == "heldout" and r["condition"] == "F2_pooled")))
    # claims audit: review labels only (gold chains and hidden records removed)
    with open(RUNS / "frec_entailment" / "claims_audit_reviewed.csv", encoding="utf8") as handle:
        rows = list(csv.DictReader(handle))
    keep = ["tag", "item_id", "condition", "hidden_hop", "r1_decl", "r2_claim_scores", "r1_verdict", "r2_verdict"]
    with open(DEST / "entailment" / "claims_audit_review_labels.csv", "w", newline="", encoding="utf8") as handle:
        writer = csv.DictWriter(handle, fieldnames=keep)
        writer.writeheader()
        writer.writerows({k: r[k] for k in keep} for r in rows)

    for path in DEST.rglob("*"):  # LF line endings, matching the repository (.gitattributes: * -text)
        if path.is_file() and path.suffix in (".md", ".csv", ".json", ".svg", ".txt"):
            data = path.read_bytes()
            if CRLF in data:
                path.write_bytes(data.replace(CRLF, LF))
    files = sorted(p for p in DEST.rglob("*") if p.is_file() and p.name != "MANIFEST.md")
    model_files = ["pytorch_model.bin", "config.json", "tokenizer.json", "spiece.model"]
    lines = ["# FREC final archive manifest", "",
             "Generated by `experiments/build_frec_final_archive.py`. All hashes are SHA-256.", "",
             "## Model (not archived; download separately)", "",
             "- `lytang/MiniCheck-Flan-T5-Large`, revision `96eafd01cee2d16cf81aaa2fb226b14f422a37b3`", ""]
    for name in model_files:
        path = MODEL_DIR / name
        lines.append(f"- `{name}`: `{sha256(path)}` ({path.stat().st_size:,} bytes)" if path.exists()
                     else f"- `{name}`: not found locally")
    lines += ["", "## Environment", "",
              f"- Entailment scoring: `.venv` (Python 3.12, CPU torch 2.15.0+cpu, transformers 4.57.6); "
              f"lexical evaluation: Python {sys.version.split()[0]}",
              "- Read-only data worktree: `D:\\11768\\silent-search-failure-data` (not archived)",
              "- Frozen-config hashes (`entailment/frozen_heldout_config.json`): `experiments/score_frec_entailment.py` was "
              "frozen with CRLF line endings and committed with LF; its CRLF-normalized content matches the frozen hash "
              "exactly. The other frozen files match byte for byte.", "",
              "## Source code and tests", "", "| File | SHA-256 |", "|---|---|"]
    lines += [f"| `{c}` | `{sha256(ROOT / c)}` |" for c in CODE]
    lines += ["", "## Archived results", "", "| File | Bytes | SHA-256 |", "|---|---|---|"]
    lines += [f"| `{p.relative_to(DEST).as_posix()}` | {p.stat().st_size:,} | `{sha256(p)}` |" for p in files]
    lines += ["", "## Deliberately not archived", "",
              "- `runs/frec_entailment/pair_cache*.jsonl`, `trajectory_scores.csv`, `heldout_trajectory_scores.csv` (caches, per-trajectory scores)",
              "- `runs/frec_entailment/claims_audit*.csv` full text and `dev_high_score_unsupported.csv` (contain dataset gold chains / hidden records)",
              "- `runs/frec_nonempty_failure/trajectories/`, `distractor_audit.csv`, `perturbation_manifest.csv`, `episode_scores.csv` (dataset text / large)",
              "- model weights, `.venv/`, the data worktree"]
    (DEST / "MANIFEST.md").write_bytes(("\n".join(lines) + "\n").encode("utf8"))
    print(f"archived {len(files)} files to {DEST}")


if __name__ == "__main__":
    main()
