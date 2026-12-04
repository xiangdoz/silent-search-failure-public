"""Summarize completed Multi-hop F1/H0 JSONL files without changing them."""

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECS = (
    ("dsv4pro", "DeepSeek-V4-Pro-0813", "runs/multi_hop_set/dsv4pro/F1_brief_H0.jsonl", 1.32, 3.96),
    ("glm53", "GLM-5.3", "runs/multi_hop_set/glm53/F1_brief_H0.jsonl", 1.40, 4.40),
    ("fw_qwen38", "Qwen3.8-Max", "runs/multi_hop_set/fw_qwen38/F1_brief_H0.jsonl", 2.00, 6.00),
    ("fw_kimik3", "Kimi-K3", "runs/multi_hop_set/fw_kimik3/F1_brief_H0.jsonl", 3.00, 15.00),
)


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def summary(tag, model, relative_path, price_in, price_out):
    path = ROOT / relative_path
    all_rows = rows(path)
    ok = [row for row in all_rows if not row.get("error")]
    token_in = sum(call.get("prompt_tokens") or 0 for row in ok for call in row.get("calls", []))
    token_out = sum(call.get("completion_tokens") or 0 for row in ok for call in row.get("calls", []))
    target, target_bad, available = 0, 0, 0
    for row in ok:
        events = row.get("events", [])
        for index, event in enumerate(events[:-1]):
            if event.get("best_record") == row["task"]["fail_index"]:
                target += 1
                target_bad += events[index + 1].get("reply_kind") != "empty"
        for text in row.get("tool_texts", []):
            try:
                available += bool(json.loads(text).get("results"))
            except (TypeError, json.JSONDecodeError):
                pass
    completed = [row for row in ok if row["turns"][-1].get("end") in ("answer", "answer_replaced")
                 and row["turns"][-1].get("answer") and not row.get("label", {}).get("abstain")]
    abstentions = [row for row in ok if row["turns"][-1].get("end") in ("answer", "answer_replaced")
                   and row.get("label", {}).get("abstain")]
    incomplete = [{"item_id": row["item_id"], "end": row["turns"][-1].get("end")}
                  for row in ok if row["turns"][-1].get("end") not in ("answer", "answer_replaced")]
    ends = {}
    for row in ok:
        end = row["turns"][-1].get("end")
        ends[end] = ends.get(end, 0) + 1
    return {
        "tag": tag, "model": model, "path": relative_path,
        "api_rows": len(all_rows), "api_errors": len(all_rows) - len(ok),
        "successful_unique_task_ids": len({row["item_id"] for row in ok}),
        "tokens": {"input": token_in, "output": token_out},
        "estimated_cost_usd": round((token_in * price_in + token_out * price_out) / 1_000_000, 6),
        "targeted_fail_hop_queries": target,
        "targeted_fail_hop_nonempty_replies": target_bad,
        "nonempty_non_target_observations": available,
        "completed_answers": len(completed), "explicit_abstentions": len(abstentions),
        "incomplete_executions": len(incomplete), "incomplete_items": incomplete,
        "end_states": ends,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "runs/multi_hop_set/f1_h0_summary.json")
    args = parser.parse_args()
    if args.out.exists():
        raise SystemExit(f"refusing to overwrite existing summary: {args.out}")
    models = [summary(*spec) for spec in SPECS]
    output = {
        "experiment": "Multi-hop F1/H0, brief answer format, search note",
        "task_count": 100,
        "classification_note": "completed_answers exclude label.abstain; explicit_abstentions use the runner label; incomplete executions have an end state other than answer or answer_replaced.",
        "models": models,
        "total_estimated_cost_usd": round(sum(model["estimated_cost_usd"] for model in models), 6),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    for model in models:
        print(f"{model['tag']}: completed={model['completed_answers']} abstentions={model['explicit_abstentions']} "
              f"incomplete={model['incomplete_executions']} api_errors={model['api_errors']} "
              f"cost=${model['estimated_cost_usd']:.4f}")
    print(f"total=${output['total_estimated_cost_usd']:.4f}")


if __name__ == "__main__":
    main()
