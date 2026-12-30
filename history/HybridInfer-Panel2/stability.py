"""Post-hoc fixed sensitivity study on all unresolved timing comparisons.
No new task, design, approval, tuned threshold or overwrite of panel evidence.
"""
from prepare import *
from measure import verify,calculate
from dispatch import _write
import runpy,statistics as st,gc,importlib
sys.path.insert(0,str(root/'source'))
import torch
torch.set_num_threads(1)
torch.set_num_interop_threads(1)
if __name__=='__main__':
    lock=sealed(Path('records'),'sensitivity')
    assert lock['script']==sha(Path('stability.py'))
    for n in [2,3,5]:
        d=(study/'rounds' if n<5 else Path('correction'))/f'r{n:03}'
        assert verify(d)['outcome']=='uncertain'
        cfg=read(d/'public/objective.json')
        if n!=5:
            m=importlib.import_module('test_'+cfg['family'])
            api=m.API
            check,run=m.make()
        else:
            # Keep all first-token checks; full 1024-token continuations checked in primary and preflight.
            path=Path('test_prefill_delta.py')
            env={}
            exec(compile(path.read_text(encoding='utf8').replace('perform(e,fn,sizes,True)','perform(e,fn,sizes,False)'),str(path),'exec'),env)
            check,run=env['make']()
            api=env['API']
        units={k:runpy.run_path(str(d/'implementation'/k/'candidate.py'))[api] for k in 'AB'}
        log=dict(checked={k:check(fn) for k,fn in units.items()},raw=[],pairs=[],start=time.time())
        gc.collect()
        gc.disable()
        try:
            for pair in range(-1,19):
                ctl='A' if (pair-1)%4<2 else 'B'
                vals={}
                for label in (['AA1','A','B','AA2'] if pair%2 else ['AA1','B','A','AA2']):
                    who=label if label in 'AB' else ctl
                    batch=[run(units[who],pair)[0] for _ in range(5)]
                    vals[label]=st.median(batch)
                    log['raw'].append(dict(pair=pair,label=label,side=who,times=batch))
                if pair>=1:log['pairs'].append(dict(A=vals['A'],B=vals['B'],aa=[vals['AA1'],vals['AA2']]))
        finally:gc.enable()
        log['elapsed']=time.time()-log['start']
        log['stats']=calculate(cfg,log['pairs'])
        _write(Path('records')/f'stability{n}.json',log)
        print(n,log['stats'],flush=True)
