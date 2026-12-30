"""Out-of-sample changes after formal measures; never a replacement for predictions."""
import sys, time, json, statistics, random
from pathlib import Path
from calibration_stats import paired
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'versions/r005'))
sys.path.insert(1,str(root.parent/'HybridInfer-Panel4'))
import torch
from hybridinfer import EngineConfig, Engine, ContinuousBatcher
from hybridinfer.core import snapshot, scheduler, timing, cache
from hybridinfer.core.routes import Routes
from test_prune import build,store

def stress():
    engine=Engine(EngineConfig())
    src,roots=build(96,5,2048,0)
    a,b=[23]*2048,[17]*2048
    rows=[(i,(a,b)[0 if i==1 else i%2],1024,None) for i in range(16)]
    cfg=EngineConfig(max_batch_size=24,prefix_capacity=1,window=64)
    def new():return cache.WindowPages(cfg,torch.device('cpu'),torch.float32)
    page=new().data[0]
    texts=[]
    for i in range(9):
        x=page.clone();x.flatten()[-1]=i+1
        texts.append(snapshot.pack_page(x))
    packets=[[(3*(i-i//5),128) for i in range(2048)] for _ in range(4)]
    costs=[64,63]+[62]*3063+[9]*7
    routes={'X':Routes('X','X'),'Y':Routes('Y','Y'),'adaptive':Routes('X','Y')}
    def prepare(n,r):
        if n==1:
            jobs=[(store(src),[memoryview(x).tobytes() for x in roots]) for _ in range(10)]
            def time_roots():
                for q,rr in jobs:got=q.invalidate(rr,route=r)
                return got
            return time_roots,10
        if n==2:
            q=ContinuousBatcher(engine,chunked_prefill=True)
            def time_group():
                q.submit_group(rows,route=r)
                return q.pending
            return time_group,1
        if n==3:
            p=new()
            enc=[texts[i%9].encode().decode() for i in range(24)]
            def time_pages():
                snapshot.load_pages(enc,p,route=r,migrating=True)
                return p.data
            return time_pages,1
        if n==4:return lambda:timing.batch_gaps(packets,route=r,shrinking=True),1
        return lambda:scheduler.plan_wave(costs,8,127,route=r),1
    out=[]
    for n in range(1,6):
        ref=prepare(n,None)[0]()
        for route in routes.values():
            got=prepare(n,route)[0]()
            assert torch.equal(got,ref) if n==3 else got==ref
        raw=[]
        for p in range(-1,25):
            row={}
            for k in (list(routes) if p%2 else list(routes)[::-1]):
                times=[]
                for _ in range(3):
                    fn,num=prepare(n,routes[k])
                    t=time.perf_counter_ns()
                    value=fn()
                    times.append((time.perf_counter_ns()-t)/(1000*num))
                    del value
                row[k]=times
            raw.append(row)
        obs={k:[statistics.median(z[k]) for z in raw[2:]] for k in routes}
        stats=paired(obs['X'],obs['Y'])
        out.append(dict(n=n,raw=raw,stats=stats,adaptive=statistics.median(obs['adaptive'])))
        print(n,stats,out[-1]['adaptive'])
    engine.close()
    (root/'report/stress.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf8',newline='\n')
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    torch.set_num_threads(1)
    with torch.inference_mode():stress()
