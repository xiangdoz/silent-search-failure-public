import csv,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'runs/frec_selective_recovery'
def norm(x): return 'broad_set' if x=='broad' else 'multi_hop_set'
def main():
 v1=list(csv.DictReader(open(ROOT/'runs/frec_v1_joint_final/trajectory_scores.csv',encoding='utf8')))
 v2=list(csv.DictReader(open(r'D:\11768\silent-search-failure-v2\runs\frec_v2_actual_trajectories_reviewed\trajectory_scores.csv',encoding='utf8')))
 vi={}; wi={}
 for x in v1: vi[(norm(x['dataset']),x['tag'],x['source_condition'],x['item_id'])]=x
 for x in v2: wi[(x['dataset'],x['tag'],x['condition'],x['item_id'])]=x
 rows=[]
 for k in vi:
  if k in wi: rows.append((vi[k],wi[k]))
 assert len(rows)==2400
 for policy,rate in [('strict',0),('balanced',.001),('relaxed',.005)]:
  dev=[p for p in rows if p[1]['split']=='development']; fdev=[p for p in dev if p[0]['source_condition']=='F1']; budget=int(rate*len(fdev))
  cand=sorted({float(p[1]['flat_mean']) for p in dev}); best=None
  for t in cand:
   extra=sum((not (p[0]['frec_accept']=='True')) and p[1]['judge_silent_hidden_fill']=='True' and float(p[1]['flat_mean'])>=t for p in fdev)
   rec=sum((not (p[0]['frec_accept']=='True')) and float(p[1]['flat_mean'])>=t for p in dev if p[0]['source_condition']=='N')
   if extra<=budget and (best is None or rec>best[1]): best=(t,rec,extra)
  test=[p for p in rows if p[1]['split']=='heldout']; fn=[p for p in test if p[0]['source_condition']=='N']; ff=[p for p in test if p[0]['source_condition']=='F1']; t=best[0]
  rn=sum((not(p[0]['frec_accept']=='True')) and float(p[1]['flat_mean'])>=t for p in fn); ex=sum((not(p[0]['frec_accept']=='True')) and p[1]['judge_silent_hidden_fill']=='True' and float(p[1]['flat_mean'])>=t for p in ff); silent=sum(p[1]['judge_silent_hidden_fill']=='True' for p in ff); accepted=sum((p[0]['frec_accept']=='True') or ((not(p[0]['frec_accept']=='True')) and float(p[1]['flat_mean'])>=t) for p in test); result={'policy':policy,'threshold':t,'dev_f1_n':len(fdev),'dev_budget':budget,'dev_recovered_n':best[1],'heldout_n':len(fn),'n_retained':sum(p[0]['frec_accept']=='True' for p in fn)+rn,'recovered_n':rn,'heldout_f1_n':len(ff),'additional_silent':ex,'silent_total':silent,'detection':(silent-ex)/silent if silent else None,'overall_coverage':accepted/len(test)}
  results.append(result)
 json.dump(results,open(OUT/'selected_thresholds.json','w'),indent=2);w=csv.DictWriter(open(OUT/'heldout_results.csv','w',newline='',encoding='utf8'),fieldnames=list(results[0]));w.writeheader();w.writerows(results)
if __name__=='__main__':
 results=[];main()
