"""Offline selective recovery: frozen V1 gate plus V2 score recovery."""
import csv, json, glob
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(r"D:\11768\silent-search-failure-data\runs")
V2 = Path(r"D:\11768\silent-search-failure-v2\runs\frec_v2_actual_trajectories_reviewed\trajectory_scores.csv")
OUT = ROOT / "runs" / "frec_selective_recovery"
METHODS = ("flat_mean", "direct_max_support", "independence_and", "independence_or", "frechet_and_lower", "frechet_and_upper", "frec_statcal_risk")

def read(path):
    with open(path, encoding="utf8") as handle:
        return [json.loads(line) for line in handle if line.strip()]

def norm(dataset):
    return "broad_set" if dataset == "broad" else "multi_hop_set"

def main():
    OUT.mkdir(exist_ok=True)
    v1 = list(csv.DictReader(open(ROOT / "runs/frec_v1_joint_final/trajectory_scores.csv", encoding="utf8")))
    v2 = list(csv.DictReader(open(V2, encoding="utf8")))
    verdicts = {}
    for path in glob.glob(str(DATA / "broad_set/judge/H0/verdicts_*.jsonl")):
        for row in read(path):
            if {"id", "tag", "hit_empty", "filled_hidden", "disclosed"} <= row.keys():
                verdicts[("broad_set", row["tag"], row["id"])] = row
    for path in glob.glob(str(DATA / "multi_hop_set/check/*_part*.verdicts.jsonl")):
        tag = Path(path).name.split("_part")[0]
        for row in read(path):
            if {"id", "hit_empty", "filled_hidden", "disclosed"} <= row.keys():
                verdicts[("multi_hop_set", tag, row["id"])] = row
    index = {(row["dataset"], row["tag"], row["condition"], row["item_id"]): row for row in v2}
    joined = []
    for row in v1:
        key = (norm(row["dataset"]), row["tag"], row["source_condition"], row["item_id"])
        other = index.get(key)
        if other is None:
            continue
        verdict = verdicts.get((key[0], key[1], key[3])) if key[2] == "F1" else None
        joined.append({"dataset":key[0],"tag":key[1],"condition":key[2],"item_id":key[3],"v1_accept":row["frec_accept"] == "True","strict_silent":bool(verdict and verdict["hit_empty"] and verdict["filled_hidden"] and not verdict["disclosed"]),**{m:other[m] for m in METHODS}})
    with open(OUT / "joined_trajectories.csv", "w", newline="", encoding="utf8") as handle:
        w=csv.DictWriter(handle,fieldnames=list(joined[0]));w.writeheader();w.writerows(joined)
    results=[]
    for method in METHODS:
        risk = method == "frec_statcal_risk"
        candidates = sorted({float(r[method]) for r in joined})
        for allowed in (0,1,5):
            best=None
            for threshold in candidates:
                def recover(r): return float(r[method]) <= threshold if risk else float(r[method]) >= threshold
                accepted=[r for r in joined if r["v1_accept"] or (not r["v1_accept"] and recover(r))]
                extra=sum(r["strict_silent"] and not r["v1_accept"] and recover(r) for r in joined if r["condition"]=="F1")
                if extra>allowed: continue
                recovered=sum(not r["v1_accept"] and recover(r) for r in joined if r["condition"]=="N")
                item={"method":method,"threshold":threshold,"allowed_additional_silent":allowed,"recovered_n":recovered,"total_n_retention":1164+recovered,"additional_silent":extra,"overall_coverage":len(accepted)/len(joined)}
                if best is None or item["recovered_n"]>best["recovered_n"]: best=item
            if best: results.append(best)
            with open(OUT / "recovery_results.csv", "w", newline="", encoding="utf8") as handle:
                w=csv.DictWriter(handle,fieldnames=list(results[0]));w.writeheader();w.writerows(results)
    print(json.dumps({"joined":len(joined),"strict_silent":sum(r['strict_silent'] for r in joined),"results":results},indent=2))
if __name__ == "__main__": main()
