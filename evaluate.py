"""Pilot comparison runner. Explicit --live opts into paid API calls."""
import argparse,csv,datetime,hashlib,json
from pathlib import Path
from lab import Harness, ROOT, RUNTIME_FILES, load

def main():
 p=argparse.ArgumentParser();p.add_argument('--live',action='store_true');p.add_argument('--deepseek',action='store_true');p.add_argument('--case',action='append');p.add_argument('--repeats',type=int,default=1);a=p.parse_args()
 if not 1<=a.repeats<=3:p.error('Repeats must be between 1 and 3.')
 if a.live and a.deepseek:
  from deepseek import configure
  configure()
 cases=[c for c in load('cases.json') if not a.case or c['id'] in a.case]
 if not cases:p.error('No matching cases')
 folder=ROOT/'runs'/('evaluation-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S-%f'));folder.mkdir(parents=True)
 for filename in ['documents.json','cases.json','reference_checks.json']:
  (folder/filename).write_text((ROOT/'data'/filename).read_text())
 files=(*RUNTIME_FILES, 'evaluate.py')
 hashes={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files}
 snapshot=folder/'code_snapshot';snapshot.mkdir()
 for filename in files:(snapshot/filename).write_bytes((ROOT/filename).read_bytes())
 (folder/'protocol.json').write_text(json.dumps({'created_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'purpose':'Development pilot, not held-out benchmark','code_hashes':hashes,'case_groups':{c['id']:c.get('event_group') for c in cases},'model_caps':{'calls':24,'seconds':180},'manual_baseline':'not_collected','human_correction_time':'not_collected','pricing':'Dollar cost not estimated without a verified tariff snapshot; compare input/output/cache tokens as a cost proxy.','review':'Assistant source review is distinct from independent human review; no automated correctness percentage.'},indent=2))
 rows=[]
 for repeat in range(a.repeats):
  for i,case in enumerate(cases):
   # Alternate run order to reduce systematic cache/order advantage.
   modes=(['single','multi'] if (i+repeat)%2==0 else ['multi','single']) if a.live else ['preview']
   for mode in modes:
    r=Harness(case,out_dir=folder).run(mode);usage=r['metrics']['usage']
    row={'case':case['id'],'event_group':case.get('event_group'),'repeat':repeat+1,'mode':mode,'run_id':r['run_id'],'status':r['status'],'error':r['error'],'seconds':r['metrics']['elapsed_seconds'],'calls':r['metrics']['model_calls'],'accepted_claims':len(r['claims']),'rejected_claims':len(r['rejected_claims']),'input_tokens':sum(u.get('prompt_tokens',0) for u in usage),'output_tokens':sum(u.get('completion_tokens',0) for u in usage),'cached_input_tokens':sum(u.get('prompt_cache_hit_tokens',0) for u in usage),'correct_claims_assistant_review':'','reviewed_claims_assistant':'','correct_claims_independent_human':'','correction_seconds_human':'','cost_usd':'not_priced'}
    rows.append(row)
    with (folder/'scoring.csv').open('w',newline='') as f:
     writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    print(json.dumps({k:row[k] for k in ['case','mode','run_id','status','seconds','calls','accepted_claims','rejected_claims']}),flush=True)
 print('REPORT_FOLDER='+str(folder),flush=True)
if __name__=='__main__':main()
