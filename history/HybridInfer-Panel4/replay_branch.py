"""Compare extracted modules with baseline behavior and isolated R4/R5 implementations."""
from pathlib import Path
import sys,json,statistics as st,runpy
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'integrated'))
from hybridinfer.core import scheduler, timing
import test_tails,test_plan
import torch

def replay(n,mod,op):
    original=runpy.run_path(str(root/f'study/rounds/r00{n}/implementation/A/candidate.py'))[mod.API]
    check,measure=mod.make()
    checks=check(op)
    out=[]
    for pair in range(-1,25):
        row={}
        for arm in (['prototype','module'] if pair%2==0 else ['module','prototype']):
            fn=original if arm=='prototype' else op
            row[arm]=[measure(fn,pair) for _ in range(3)]
        out.append(row)
    result={}
    for k in ('prototype','module'):
        v=[st.median(m[0] for m in x[k]) for x in out[2:]]
        cells=[st.median(st.median(m[1][i] for m in x[k]) for x in out[2:]) for i in range(4)]
        result[k]=dict(median_us=st.median(v),bins=cells)
    print(n,checks,result)
    return dict(checks=checks,medians=result,raw=out)

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    torch.set_num_threads(1)
    rows=[replay(4,test_tails,timing.batch_gaps),replay(5,test_plan,scheduler.plan_wave)]
    (root/'report/replay.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf8',newline='\n')
