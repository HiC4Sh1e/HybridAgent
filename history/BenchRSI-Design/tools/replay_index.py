"""Recompute selected policies from the same-process paired historical screen.
Original records remain the source of truth. No hardware actions or implementation.
"""
from pathlib import Path
import sys,statistics,json,shutil,gzip
HOME=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HOME/'tools/pilot_scripts'))
from dispatch import read,need,sha,_write,_digest
from gate import approved
from measure import begin

STAMP='79f37e8c02370e022fd439e4bc0674d18a448128b3f28f455ecae90c5d27a80e'
L=[64,128,256,512]
def process(path,policy):
    need(sha(path)==STAMP,'not the original screen')
    logs=[json.loads(s) for s in gzip.open(path,'rt',encoding='utf8')]
    h=logs[0]
    need((h['output_tokens'],h['ranks'],h['capacity'],h['repeats'])==(1024,8,526848,8)
        and logs[-1]['ok'] is True,'invalid screen')
    expected={x['length']:x['expected'] for x in logs if x['event']=='prefix'}
    records={}
    summary=[]
    paired=[]
    for n in L:
        length=n*1024
        selected=[x for x in logs if x.get('event')=='request' and x['length']==length]
        need(len(selected)==27,'missing repeated run')
        trajectory=set()
        for x in selected:
            need(x['ok'] and x['output_digest']==expected[length] and x['first_difference'] is None
                 and x['tokens']==sum(a[1] for a in x['packets'])==1024 and x['hits']==length-128,'quality gate')
            trajectory.add(_digest(x['speculative_decoding']['rounds']))
            value=(x['packets'][-1][0]-x['packets'][0][0])/1023
            need(abs(value-x['tpot_ms'])<1e-9,'clock mismatch')
            order=['local','shared','group']
            if x['rep']%2==0:order.reverse()
            need(x['variant']==order[x['order']] and x['phase']==('warmup' if x['rep']==0 else 'measure'),'bad pairing')
            key=(n,x['rep'],x['variant'])
            need(key not in records,'duplicate record')
            records[key]=x
        need(len(trajectory)==1,'speculation changed across same-length candidates')
        for name in ('local','shared','group'):
            rows=[records[n,i,name] for i in range(1,9)]
            summary.append(dict(length=n,variant=name,**{k:statistics.mean(x[k] for x in rows)
                for k in ['tpot_ms','itl_ms','ttft_ms','tokens_per_round','token_gap_p99_ms']}))
    for i in range(1,9):
        values={s:statistics.mean(records[n,i,p[str(n)]]['tpot_ms'] for n in L) for s,p in policy.items()}
        paired.append(dict(id=str(i),workload='equal-length-64/128/256/512',aa=None,**values))
    return paired,summary

def main(r):
    f,b,v,a=approved(r)
    need(all(x['permit']!='none' for x in a['contracts'].values()),'no permission for paired read')
    policy={s:read(r/'implementation'/s/'proposal.json')['policy'] for s in 'AB'}
    path=r/'evidence/screen.jsonl.gz'
    if not path.exists():
        begin(r)
        source=HOME.parent/'HybridInfer/benchmarks/data/main29/screen.jsonl.gz'
        need(sha(source)==STAMP,'wrong source')
        shutil.copyfile(source,path)
    pairs,summary=process(path,policy)
    out=dict(scope='history',contract_hash=_digest(f['config']),artifact=path.name,rows=pairs,
        outcomes={s:dict(status='ok',reason='output digest, packet clock, speculative rounds and order checked') for s in 'AB'})
    for name,record in [('by_length.json',summary),('measurement.json',out)]:
        dest=path.with_name(name)
        if dest.exists():need(read(dest)==record,'replay drift')
        else:_write(dest,record)
    print(policy,[(s,statistics.mean(p[s] for p in pairs)) for s in 'AB'])
if __name__=='__main__':main(HOME/'rounds/index')
