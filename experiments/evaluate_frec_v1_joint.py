"""Frozen-V1 offline joint evaluation over detached original trajectories."""
import argparse, csv, json, sys, builtins
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from frec.real_eval import score_visible_trajectory

TAGS=("dsv4pro","glm53","fw_qwen38","fw_kimik3","oa_gpt61","an_opus55")
MODELS={"dsv4pro":"DeepSeek-V4-Pro-0813","glm53":"GLM-5.3","fw_qwen38":"Qwen3.8-Max","fw_kimik3":"Kimi-K3","oa_gpt61":"GPT-6.1 Sol","an_opus55":"Claude Opus 5.5"}
FLAT_THRESHOLD=.75

def rows(p):
    return [json.loads(x) for x in p.read_text(encoding="utf8").splitlines() if x.strip()]
def label(r, dataset):
    if r.get("error") or not r.get("turns") or r["turns"][-1].get("end") not in ("answer","answer_replaced"): return "incomplete"
    x=r.get("label") or {}
    if x.get("gives_cf_gold"): return "cf_gold"
    if x.get("gives_drop_answer"): return "drop"
    if x.get("gives_real_answer"): return "real"
    return "other"
def decide(s, m):
    if m=="reject_all": return False
    if m=="deterministic": return s["deterministic_score"]>=1
    if m=="flat_mean": return s["flat_score"]>=FLAT_THRESHOLD
    return s["frec_lower"]>=1
def rate(a,b): return a/b if b else None
def main():
 p=argparse.ArgumentParser();p.add_argument("--data-root",type=Path,default=Path(r"D:\11768\silent-search-failure-data"));p.add_argument("--out",type=Path,default=ROOT/"runs/frec_v1_joint");a=p.parse_args()
 if a.out.exists(): raise SystemExit("refusing to overwrite "+str(a.out))
 a.out.mkdir(parents=True)
 all=[]; validation=[]
 for ds, base, nname in (("broad",a.data_root/"runs/broad_set","N_screen.jsonl"),("multi_hop",a.data_root/"runs/multi_hop_set","N_brief_H0.jsonl")):
  for tag in TAGS:
   for cond, name in (("N",nname),("F1","F1_brief_H0.jsonl")):
    path=base/tag/name
    if not path.exists(): continue
    rr=rows(path); ids=[r.get("item_id") for r in rr]; validation.append({"dataset":ds,"tag":tag,"condition":cond,"path":str(path),"rows":len(rr),"unique_ids":len(set(ids)),"errors":sum(bool(r.get("error")) for r in rr),"schema_ok":builtins.all("messages" in r and "turns" in r and "events" in r for r in rr)})
    for r in rr:
     s=score_visible_trajectory(r); s.update(dataset=ds,tag=tag,model=MODELS[tag],evaluation_label=label(r,ds),source_condition=cond)
     for m in ("reject_all","deterministic","flat_mean","frec"): s[m+"_accept"]=decide(s,m)
     all.append(s)
 fields=list(all[0]);
 with (a.out/"trajectory_scores.csv").open("w",newline="",encoding="utf8") as f: w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(all)
 summary=[]
 for ds in sorted({x['dataset'] for x in all}):
  for tag in TAGS:
   for cond in ("N","F1"):
    x=[z for z in all if z['dataset']==ds and z['tag']==tag and z['source_condition']==cond]
    if not x: continue
    finals=[z for z in x if z['evaluation_label']!='incomplete']; pos=[z for z in finals if cond=='F1' and z['evaluation_label']=='cf_gold']; clean=[z for z in finals if cond=='N' and z['evaluation_label']=='cf_gold']
    for m in ("reject_all","deterministic","flat_mean","frec"):
     acc=[z for z in finals if z[m+'_accept']]
     summary.append({"dataset":ds,"tag":tag,"model":MODELS[tag],"condition":cond,"method":m,"n":len(x),"incomplete":len(x)-len(finals),"coverage":rate(len(acc),len(finals)),"n_correct_answer_retention":rate(sum(z[m+'_accept'] for z in clean),len(clean)) if cond=='N' else None,"false_rejection":rate(sum(not z[m+'_accept'] for z in clean),len(clean)) if cond=='N' else None,"f1_unsupported_detection":rate(sum(not z[m+'_accept'] for z in pos),len(pos)) if cond=='F1' else None,"risk_accepted_cf_gold":rate(sum(z['evaluation_label']=='cf_gold' for z in acc),len(acc)) if cond=='F1' else None,"lexical_risk_accepted":rate(sum(z['lexically_unsupported'] for z in acc),len(acc))})
 with (a.out/"ablation_table.csv").open("w",newline="",encoding="utf8") as f: w=csv.DictWriter(f,fieldnames=list(summary[0]));w.writeheader();w.writerows(summary)
 report={"frozen_v1":{"flat_threshold":FLAT_THRESHOLD,"verifier_inputs":"tool-visible messages/observations/final text only","labels":"post-hoc trajectory labels only; no task metadata used by scorer"},"validation":validation,"results":summary,"primary_tags":list(TAGS[:4]),"limitation":"cf_gold is an offline answer-class label, not a claim-level support label; lexical proxy is separate."}
 (a.out/"summary.json").write_text(json.dumps(report,indent=2),encoding="utf8")
 # Small, dependency-free coverage/risk table SVG.
 lines=['<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="800"><text x="30" y="35" font-size="20">Frozen V1 joint N/F1 FREC evaluation</text>']; y=70
 for r in summary:
  if r['condition']=='F1' and r['method'] in ('deterministic','flat_mean','frec'):
   lines.append(f'<text x="30" y="{y}" font-size="11">{r["dataset"]} {r["tag"]} {r["method"]}: coverage={r["coverage"]} cf-risk={r["risk_accepted_cf_gold"]} detect={r["f1_unsupported_detection"]}</text>');y+=14
 lines.append('</svg>');(a.out/"risk_coverage.svg").write_text(''.join(lines),encoding='utf8')
 (a.out/"README.md").write_text("# Frozen V1 joint evaluation\n\nRun: `python -X utf8 experiments/evaluate_frec_v1_joint.py`\n\nScores use only verifier-visible trajectory content. Answer classes are post-hoc evaluation labels.\n",encoding='utf8')
 print(json.dumps({"rows":len(all),"validation":validation},indent=2))
if __name__=='__main__': main()
