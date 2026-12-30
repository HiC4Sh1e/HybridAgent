"""Derive guidance decisions without rewriting the two original pilot ledgers."""
from pathlib import Path
import sys,statistics,json
HOME=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HOME/'tools/pilot_scripts'))
from dispatch import read,need,sha,_write,tree
from panel import outcome
from measure import verify
from replay_index import process
from calibrate import evaluate
sys.path.append(str(HOME/'skills/ascend-bench-rsi/scripts'))
from guidance import assess,shared_limit
def report():
    out={}
    for name in ('host','index'):
        r=HOME/'rounds'/name
        case=outcome(r)
        result=verify(r)
        v=read(r/'review/verdict.json')
        raw=read(r/'evidence/measurement.json')
        if name=='host':
            truth=read(r/'evidence/timings.json')
            need(truth['rows']==raw['rows'] and min(truth['checks'].values())==194,'host raw drift')
            need(truth['runner']==sha(HOME/'tools/bench_host.py'),'pilot runner changed')
            case['baseline_us']=statistics.median(statistics.mean(x['baseline']) for x in truth['details'])
        else:
            pairs,by=process(r/'evidence/screen.jsonl.gz',{k:read(r/'review'/(k+'.json'))['policy'] for k in 'AB'})
            need(pairs==raw['rows'] and by==read(r/'evidence/by_length.json'),'history drift')
            case['best_observed_by_length']=statistics.mean(min(x['tpot_ms'] for x in by if x['length']==n) for n in (64,128,256,512))
            case['counterfactual']=shared_limit(read(HOME/'diagnosis.json'))
        case['observations']=result['stats']
        case['rebased_guidance']=assess(result['preferred'],result['measured'],{k:x['status'] for k,x in raw['outcomes'].items()})
        case['ranges']={k:x['range'] for k,x in v['plans'].items()}
        out[name]=case
    out['calibration']=evaluate()
    need(out['calibration']==read(HOME/'calibration/result.json'),'calibration drift')
    return out
if __name__=='__main__':
    data=report()
    p=HOME/'report/summary.json'
    if p.exists():need(data==read(p),'unexpected result drift')
    else:_write(p,data)
    for label in ('host','index'):
        print(label,data[label]['preferred'],data[label]['rebased_guidance']['state'])
    print('best observed',data['index']['best_observed_by_length'])
