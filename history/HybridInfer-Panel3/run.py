"""Capture already approved CPU runs. One immutable receipt per task."""
from pathlib import Path
import os,sys,time,runpy,importlib,random,json,traceback,statistics,gc
from prepare import root,lab,read,sha,gate,sealed
from dispatch import _digest,_write
from measure import begin
from raw_pairs import export
import torch
sys.path.insert(0,str(root/'source'))
torch.set_num_threads(1)
torch.set_num_interop_threads(1)
def run(n):
    d=Path('study/rounds')/f'r{n:03}'
    f,b,v,a=gate.approved(d)
    cfg=f['config']
    allowed=[k for k in 'AB' if v['plans'][k]['permit']!='none']
    rec=begin(d)
    e=d/'evidence'
    started=time.time()
    sample=[]
    log=dict(started=started,version=[sys.version,torch.__version__],cfg=cfg,observations=[],outcomes={},contract=sealed(Path('hidden'),str(n)),scripts={p:sha(Path(p)) for p in ['run.py','test_'+cfg['family']+'.py','prepare.py']},archive=sha(Path('source.zip')))
    outcomes=log['outcomes']
    if allowed:
        q=importlib.import_module('test_'+cfg['family'])
        api={k:runpy.run_path(str(d/'implementation'/k/'candidate.py'))[q.API] for k in allowed}
        check,measure=q.make()
        log['baseline']=[]
        if hasattr(q,'baseline'):
            for i in range(-1,7):
                val,detail=measure(q.baseline,i)
                log['baseline'].append(dict(value=val,detail=detail,warm=i<1))
        for k in allowed:
            try:
                detail=check(api[k])
                outcomes[k]=dict(status='ok',reason=json.dumps(detail,ensure_ascii=False))
            except Exception:
                outcomes[k]=dict(status='incorrect',reason=traceback.format_exc().replace(str(root),'.'))
        _write(e/'source-log.json',log)
        if len(allowed)==2 and all(i['status']=='ok' for i in outcomes.values()):
            gc.collect()
            gc.disable()
            try:
                for p in range(-1,cfg['min_pairs']+1):
                    ab=['A','B'] if p%2 else ['B','A']
                    ctl='A' if (p-1)%4<2 else 'B'
                    seq=['AA1',*ab,'AA2']
                    for label in seq:
                        who=ctl if label.startswith('AA') else label
                        buf=[measure(api[who],p) for _ in range(3)]
                        val=statistics.median(x[0] for x in buf)
                        notes=dict(times=[x for x,y in buf],detail=[y for x,y in buf])
                        row=dict(id=f'{p}-{label}',label=label,pair=str(p),workload=_digest([log['contract'],cfg,p]),value=val)
                        log['observations'].append(dict(**row,who=who,phase='formal' if p>0 else 'warm',detail=notes))
                        if p>0:sample.append(row)
            finally:gc.enable()
    log['finished']=time.time()
    _write(e/'source-log.json',log)
    _write(e/'runner.json',dict(receipt_sha256=sha(e/'receipt.json'),outcomes=outcomes,samples=sample,sources={'source-log.json':sha(e/'source-log.json')}))
    export(d)
    print(outcomes)
    print({k:statistics.median(z['value'] for z in sample if z['label']==k) for k in 'AB'} if sample else 'no pair')
if __name__=='__main__':run(int(sys.argv[1]))
