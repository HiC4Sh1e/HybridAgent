"""Post hoc distribution shifts under the supplemental review. No official relabeling."""
import sys, json, runpy, time, random
from statistics import median
from ablate_branch import BRANCH, ROOT, arms
sys.path.insert(0,str(BRANCH))
import torch
from hybridinfer import ContinuousBatcher,Engine,EngineConfig
from hybridinfer.core import cache,scheduler,snapshot,timing
from test_prune import build,store


def run(name, funcs, setup, loops):
    rng=random.Random(2994)
    data=[]
    for p in range(-1,25):
        row={}
        for arm in (['on','off'] if p%2 else ['off','on']):
            op=funcs[arm]
            seq=[]
            for _ in range(3):
                work=setup(loops)
                t=time.perf_counter_ns()
                for args in work:
                    result=op(*args)
                seq.append((time.perf_counter_ns()-t)/(1000*loops))
            row[arm]=seq
        data.append(row)
    x,y=[[median(z[a]) for z in data[2:]] for a in ('on','off')]
    ratio=lambda a,b:100*(1-median(a)/median(b))
    def draw():
        idx=rng.choices(range(24),k=24)
        return ratio([x[i] for i in idx],[y[i] for i in idx])
    draws=sorted(draw() for _ in range(3000))
    out=dict(name=name,on=median(x),off=median(y),pct=ratio(x,y),ci=[draws[74],draws[2924]])
    print(name,*(round(z,2) for z in (out['on'],out['off'],out['pct'],*out['ci'])))
    return dict(**out,raw=data)


def main():
    torch.set_num_threads(1)
    out=[]
    f,_=arms(cache.PrefixStore.invalidate)
    for length in (8,4096):
        for m in range(2,8):
            src,rs=build(32,m,length,-1)
            expected=[k for k in src if k.startswith(tuple(rs))]
            for op in f.values():assert op(store(src),rs)==expected
            out.append(run(f'roots-{length}-{m}',f,lambda n:[(store(src),[memoryview(x).tobytes() for x in rs]) for _ in range(n)],8))
    e=Engine(EngineConfig())
    f,_=arms(scheduler.ContinuousBatcher.submit_group)
    a,b=[23]*16384,[24]*16384
    rows=[(i,b if i%2 else a,1024,None) for i in range(8)]
    q=lambda:ContinuousBatcher(e,chunked_prefill=True)
    first=q(); second=q()
    f['on'](first,rows);f['off'](second,rows)
    assert first.pending==second.pending
    out.append(run('alternating',f,lambda n:[(q(),rows) for i in range(n)],1))
    e.close()
    f,_=arms(snapshot.load_pages)
    cfg=EngineConfig(max_batch_size=32,prefix_capacity=1,window=128)
    def new():return cache.WindowPages(cfg,torch.device('cpu'),torch.float32)
    page=new().data[0]
    texts=[]
    for i in range(32):
        x=page.clone()
        x.flatten()[-1]=i
        texts.append(snapshot.pack_page(x))
    for label,idx in [('aabb',[0,0,1,1]*8),('ninth',list(range(8))+[8]*24),('unique',list(range(32)))]:
        def setup(n):return [([texts[i].encode().decode() for i in idx],new()) for _ in range(n)]
        x,y=setup(2)
        f['on'](*x);f['off'](*y)
        assert torch.equal(x[1].data,y[1].data)
        out.append(run(label,f,setup,1))
    b=runpy.run_path(str(ROOT/'study/rounds/r004/implementation/B/candidate.py'))['batch_gaps']
    f={'on':timing.batch_gaps,'off':b}
    for k in (128,129,99):
        rows=[[(i,128) for i in range(4096)] for _ in range(8)]
        rows[-1][-1]=(4095,k)
        assert f['on'](rows)==b(rows)==(0,0,0,1)
        out.append(run(f'packets-{k}',f,lambda n:[(rows,)]*n,1))
    (ROOT/'report/stress.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf8',newline='\n')


if __name__=='__main__':
    if not __debug__:raise RuntimeError("assertions required")
    with torch.inference_mode():main()
