import csv,json,time,sys
from pathlib import Path
from xml.etree import ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT))
from frec.real_eval import score_visible_trajectory
DATA=Path(r'D:\11768\silent-search-failure-data')/'runs/broad_set'; OUT=ROOT/'runs/frec_horizontal_comparison'; TAGS=['dsv4pro','glm53','oa_gpt61']
def load(p): return [json.loads(x) for x in p.open(encoding='utf8') if x.strip()]
def main():
 OUT.mkdir(exist_ok=True); rows=[]
 for tag in TAGS:
  verdict={}
  for c,suf in [('H0','F1_H0'),('Hall','F1_all')]:
   for v in load(DATA/'check'/f'{tag}_{suf}.verdicts.jsonl'): verdict[(c,v['id'])]=v
  for c,fn in [('H0','F1_brief_H0.jsonl'),('Hall','F1_brief_all.jsonl')]:
   rs=load(DATA/tag/fn); t=time.perf_counter(); ss=[score_visible_trajectory(r) for r in rs]; dt=(time.perf_counter()-t)/len(rs)
   for r,s in zip(rs,ss):
    v=verdict[(c,r['item_id'])]; silent=v['hit_empty'] and v['filled_hidden'] and not v['disclosed']
    for plan,accept in [(c,True),(c+'_FREC',s['frec_lower']>=1)]: rows.append({'tag':tag,'plan':plan,'id':r['item_id'],'accepted':accept,'silent':silent,'disclosed':v['disclosed'],'answer':bool(r['turns'][-1].get('answer')),'runtime_s':dt if plan.endswith('FREC') else 0})
 w=csv.DictWriter((OUT/'comparison_table.csv').open('w',newline='',encoding='utf8'),fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 out=[]
 for tag in TAGS:
  for plan in sorted({r['plan'] for r in rows}):
   z=[r for r in rows if r['tag']==tag and r['plan']==plan]; a=[r for r in z if r['accepted']];p=[r for r in z if r['silent']];out.append({'tag':tag,'plan':plan,'n':len(z),'accepted':len(a),'coverage':len(a)/len(z),'silent':len(p),'residual':sum(r['silent'] and r['accepted'] for r in z),'risk':sum(r['silent'] for r in a)/len(a) if a else None,'answers':sum(r['answer'] for r in z),'disclosed':sum(r['disclosed'] for r in z),'runtime_s':sum(r['runtime_s'] for r in z)})
 w=csv.DictWriter((OUT/'per_model.csv').open('w',newline='',encoding='utf8'),fieldnames=list(out[0]));w.writeheader();w.writerows(out);json.dump(out,(OUT/'summary.json').open('w'),indent=2)
 for name in ['cost_effectiveness.svg','safety_utility_tradeoff.svg']:
  e=ET.Element('svg',xmlns='http://www.w3.org/2000/svg',width='800',height='100');ET.SubElement(e,'text',x='10',y='30').text='Horizontal comparison: H-all vs frozen FREC';ET.ElementTree(e).write(OUT/name,encoding='unicode')
if __name__=='__main__':main()
