"""Paired runner for local, explicitly authorized CPU experiments only."""
import sys,os,platform,random,statistics,datetime,time,json,runpy,gc
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT/'source'),str(ROOT/'skills/ascend-bench-rsi/scripts')]
from dispatch import _write,read,need,tree,sha,_digest
from gate import approved
from measure import begin
import torch
torch.set_num_threads(1)
torch.set_num_interop_threads(1)
def getmodule(r,k):
    return runpy.run_path(str(r/'implementation'/k/'candidate.py'))
def factory(key,r,allowed):
    if key=='cache-search':
        import prefixbench as q
        methods={'base':q.REF,**{k:getmodule(r,k)['match'] for k in allowed}}
        ref=q.service(q.REF)
        groups=q.workload()
        def check(k):
            n=q.validate(methods[k])
            need(ref==q.service(methods[k]),'service mismatch')
            return f'{n} identity/order checks + 3 concurrent 1024-token streams & snapshot equality'
        return check,lambda k:q.execute(methods[k],groups)
    if key=='stream':
        import streambench
        session=streambench.prepare()
        policies={'base':dict(batch='4',chunk='blocking',packed='off')}
        policies.update({k:read(r/'implementation'/k/'proposal.json')['policy'] for k in allowed})
        return lambda k:'full validation included in every execution',lambda k:session.run(policies[k])
    import importlib
    return importlib.import_module(key+'bench').factory(r,allowed,getmodule)
def main(r):
    f,b,v,auth=approved(r)
    allowed=[k for k in 'AB' if v['plans'][k]['permit']!='none']
    cfg=f['config']
    need(cfg['scope']=='cpu','only CPU')
    receipt=begin(r)
    e=r/'evidence'
    started=time.time()
    log=dict(config=cfg,versions=[sys.version,torch.__version__,platform.machine()],source=sha(ROOT/'source.zip'),
             scripts={p.name:sha(p) for p in ROOT.glob('*.py')},receipt=_digest(receipt),observations=[],started=started)
    samples=[]
    outcomes={}
    path=e/'source-timings.json'
    _write(path,log)
    if allowed:
        check,execute=factory(cfg['family'],r,allowed)
        for k in ['base']+allowed:
            try:
                notes=check(k)
                for _ in range(2):
                    perf,detail=execute(k)
                    log['observations'].append(dict(phase='warmup',side=k,value=perf,detail=detail))
                if k!='base':outcomes[k]=dict(status='ok',reason=notes)
            except (ValueError,AssertionError,RuntimeError,TypeError) as err:
                if k=='base':raise
                outcomes[k]=dict(status='incorrect',reason=type(err).__name__+': '+str(err))
        _write(path,log)
    if len(outcomes)==2 and all(x['status']=='ok' for x in outcomes.values()):
        gc.collect()
        gc.disable()
        try:
            for pair in range(1,cfg['min_pairs']+1):
                sides=['A','B'] if pair%2 else ['B','A']
                ctl='A' if (pair-1)%4<2 else 'B'
                sequence=['base','AA1',*sides,'AA2'] if pair%2 else ['AA1',*sides,'AA2','base']
                for label in sequence:
                    k=ctl if label.startswith('AA') else label
                    value,detail=execute(k)
                    row=dict(id=f'{pair}-{label}',pair=str(pair),label=label,workload=_digest(cfg),value=value)
                    log['observations'].append(dict(**row,phase='measure',side=k,detail=detail))
                    if label!='base':samples.append(row)
        finally:gc.enable()
    log['finished']=time.time()
    log['outcomes']=outcomes
    _write(path,log)
    _write(e/'runner.json',dict(receipt_sha256=sha(e/'receipt.json'),outcomes=outcomes,samples=samples,
                                sources={path.name:sha(path)}))
    print(outcomes)
    print({label:statistics.median(x['value'] for x in log['observations'] if x.get('label')==label)
      for label in sorted(set(x['label'] for x in log['observations'] if x['phase']=='measure'))})
if __name__=='__main__':main(Path(sys.argv[1]))
