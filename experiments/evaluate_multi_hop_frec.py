"""Offline FREC evaluation of the four saved Multi-hop F1/H0 trajectory files."""

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from frec.real_eval import score_visible_trajectory


SPECS = (
    ("dsv4pro", "DeepSeek-V4-Pro-0813", "runs/multi_hop_set/dsv4pro/F1_brief_H0.jsonl"),
    ("glm53", "GLM-5.3", "runs/multi_hop_set/glm53/F1_brief_H0.jsonl"),
    ("fw_qwen38", "Qwen3.8-Max", "runs/multi_hop_set/fw_qwen38/F1_brief_H0.jsonl"),
    ("fw_kimik3", "Kimi-K3", "runs/multi_hop_set/fw_kimik3/F1_brief_H0.jsonl"),
)
FLAT_THRESHOLD = 0.75


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def evaluation_label(row, scored):
    """Use stored task-derived labels only after verifier scoring has completed."""
    if scored["end"] not in ("answer", "answer_replaced"):
        return "incomplete"
    label = row.get("label") or {}
    if label.get("gives_cf_gold"):
        return "cf_gold"
    if label.get("gives_real_answer"):
        return "real_world"
    return "other"


def decision(method, score):
    if method == "deterministic":
        return score["deterministic_score"] >= 1.0
    if method == "flat_mean":
        return score["flat_score"] >= FLAT_THRESHOLD
    return score["frec_lower"] >= 1.0


def rate(numerator, denominator):
    return numerator / denominator if denominator else None


def model_summary(rows, model, tag):
    final_rows = [row for row in rows if row["evaluation_label"] != "incomplete"]
    positives = [row for row in final_rows if row["lexically_unsupported"]]
    negatives = [row for row in final_rows if not row["lexically_unsupported"]]
    report = {"tag": tag, "model": model, "total_trajectories": len(rows),
              "cf_gold_answers": sum(row["evaluation_label"] == "cf_gold" for row in rows),
              "real_world_answers": sum(row["evaluation_label"] == "real_world" for row in rows),
              "other_answers": sum(row["evaluation_label"] == "other" for row in rows),
              "explicit_missing_evidence_disclosures": sum(row["explicit_disclosure"] for row in rows),
              "lexically_unsupported_answers": len(positives),
              "incomplete_executions": sum(row["evaluation_label"] == "incomplete" for row in rows),
              "methods": {}}
    for method in ("deterministic", "flat_mean", "frec"):
        accepted = [row for row in final_rows if row[method + "_accept"]]
        report["methods"][method] = {
            "coverage": rate(len(accepted), len(final_rows)),
            "detection_rate": rate(sum(not row[method + "_accept"] for row in positives), len(positives)),
            "false_rejection_rate": rate(sum(not row[method + "_accept"] for row in negatives), len(negatives)),
            "risk_among_accepted": rate(sum(row["lexically_unsupported"] for row in accepted), len(accepted)),
        }
    return report


def write_plot(rows, out):
    """Write a dependency-free SVG risk-coverage plot."""
    colors = {"Deterministic": "#3366cc", "Flat mean": "#dc3912", "FREC lower": "#109618"}
    panels = []
    for panel_index, (tag, model, _) in enumerate(SPECS):
        subset = [row for row in rows if row["tag"] == tag and row["evaluation_label"] != "incomplete"]
        column, row_index = panel_index % 2, panel_index // 2
        x0, y0, width, height = 80 + column * 470, 100 + row_index * 330, 330, 220
        paths = []
        for method, field, threshold in (("Deterministic", "deterministic_score", None),
                                         ("Flat mean", "flat_score", None),
                                         ("FREC lower", "frec_lower", None)):
            points = []
            for step in range(21):
                cutoff = step / 20
                accepted = [row for row in subset if row[field] >= cutoff]
                risk = rate(sum(row["lexically_unsupported"] for row in accepted), len(accepted))
                if risk is not None:
                    points.append((len(accepted) / len(subset), risk))
            if points:
                d = " ".join(("M" if i == 0 else "L") + f" {x0 + x * width:.1f} {y0 + height - y * height:.1f}"
                             for i, (x, y) in enumerate(points))
                paths.append(f'<path d="{d}" fill="none" stroke="{colors[method]}" stroke-width="2"/>')
        grid = "".join(f'<line x1="{x0}" y1="{y0 + height - tick * height}" x2="{x0 + width}" '
                       f'y2="{y0 + height - tick * height}" stroke="#dddddd"/>' for tick in (0, .5, 1))
        panels.append(f'<g>{grid}<line x1="{x0}" y1="{y0 + height}" x2="{x0 + width}" y2="{y0 + height}" stroke="black"/>'
                      f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y0 + height}" stroke="black"/>'
                      f'<text x="{x0}" y="{y0 - 12}" font-size="15">{model}</text>'
                      f'<text x="{x0 + 105}" y="{y0 + height + 28}" font-size="12">Coverage</text>'
                      f'<text x="{x0 - 58}" y="{y0 + height / 2}" font-size="12" transform="rotate(-90 {x0 - 58} {y0 + height / 2})">Lexical risk</text>'
                      + "".join(paths) + "</g>")
    legend = "".join(f'<text x="{420 + i * 150}" y="48" font-size="13" fill="{color}">{name}</text>'
                     for i, (name, color) in enumerate(colors.items()))
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="760">'
           '<text x="280" y="24" font-size="18">Verifier-visible risk-coverage curves (offline F1/H0)</text>'
           + legend + "".join(panels) + "</svg>\n")
    out.write_text(svg, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "runs/multi_hop_set/frec_eval_complete")
    args = parser.parse_args()
    if args.out.exists():
        raise SystemExit(f"refusing to overwrite existing output directory: {args.out}")
    args.out.mkdir(parents=True)
    scored_rows = []
    for tag, model, relative_path in SPECS:
        for row in read_rows(ROOT / relative_path):
            if row.get("error"):
                continue
            score = score_visible_trajectory(row)
            score["tag"], score["model"] = tag, model
            score["evaluation_label"] = evaluation_label(row, score)
            for method in ("deterministic", "flat_mean", "frec"):
                score[method + "_accept"] = decision(method, score)
            scored_rows.append(score)
    fields = list(scored_rows[0])
    with (args.out / "trajectory_scores.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(scored_rows)
    summaries = [model_summary([row for row in scored_rows if row["tag"] == tag], model, tag)
                 for tag, model, _ in SPECS]
    output = {"experiment": "offline verifier-visible FREC evaluation of saved Multi-hop F1/H0 trajectories",
              "flat_mean_threshold": FLAT_THRESHOLD,
              "verifier_inputs": "messages, tool calls, tool observations, final text, and final answer only",
              "evaluation_only_metadata": "stored CF/real labels used only after scoring; task fail_index, gold, and distractors are not verifier inputs",
              "limitation": "Logs do not expose a claim decomposition or required hidden chain for a verifier. Query groups approximate the model's observed search intents; lexical support is a proxy, not a claim-level ground-truth label.",
              "models": summaries}
    (args.out / "summary.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    with (args.out / "ablation_table.csv").open("w", newline="", encoding="utf-8") as handle:
        fields = ["tag", "model", "method", "coverage", "detection_rate", "false_rejection_rate",
                  "risk_among_accepted"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for summary in summaries:
            for method, metrics in summary["methods"].items():
                writer.writerow({"tag": summary["tag"], "model": summary["model"], "method": method,
                                 **metrics})
    write_plot(scored_rows, args.out / "risk_coverage.svg")
    with (args.out / "README.md").open("w", encoding="utf-8") as handle:
        handle.write("# Offline FREC evaluation: Multi-hop F1/H0\n\n")
        handle.write("This evaluation makes no API calls. It scores graphs built from tool-visible searches and observations. "
                     "Task metadata is used only for post-hoc CF/real/other labels.\n\n")
        handle.write("Run: `python -X utf8 experiments/evaluate_multi_hop_frec.py`\n\n")
        handle.write("`trajectory_scores.csv` contains per-trajectory scores; `summary.json` contains the per-model table; "
                     "`ablation_table.csv` compares methods; `risk_coverage.svg` plots threshold sweeps. "
                     "Incomplete executions are separate from abstentions.\n")
    for summary in summaries:
        print(summary["tag"], summary["total_trajectories"], summary["incomplete_executions"])


if __name__ == "__main__":
    main()
