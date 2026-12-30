"""Independent input and invariants for the integrated CPU branch."""
from collections import OrderedDict
import sys, inspect, time
from pathlib import Path
import torch
from hybridinfer import Engine, EngineConfig, ContinuousBatcher
from hybridinfer.core import cache, scheduler, snapshot, timing
from hybridinfer.core.routes import Routes
from hybridinfer.core.cache import encode_ids
p4=Path(__file__).resolve().parent.parent/'HybridInfer-Panel4'
sys.path.insert(0,str(p4))
from test_prune import build,store

def roots():
    import test_prune
    from array import array
    from types import SimpleNamespace
    import random
    cases=[]
    for length in [8,2048]:
        def key(i):
            a=array('I',[1])*length
            a[-1]=i
            return a.tobytes()
        src=[key(i%5 if i<20 else 10+i)+i.to_bytes(4,'little') for i in range(96)]
        random.Random(731).shuffle(src)
        src=OrderedDict((k,SimpleNamespace(page=i)) for i,k in enumerate(src))
        cases.append((src,[key(i) for i in range(5)]))
    def check(r):
        fn=lambda p,ks:p.invalidate(ks,route=r)
        out=test_prune.make()[0](fn)
        for src,rr in cases:
            q=store(src)
            expected=[k for k in src if k.startswith(tuple(rr))]
            assert len(expected)==20 and fn(q,rr)==expected
            assert q.pages.free==[src[k].page for k in expected]
            assert list(q.entries)==[k for k in src if k not in expected]
        return out
    def measure(r,f):
        src,rr=cases[f]
        data=[(store(src),[memoryview(root).tobytes() for root in rr]) for _ in range(12)]
        t=time.perf_counter_ns()
        for q,rs in data:q.invalidate(rs,route=r)
        return (time.perf_counter_ns()-t)/12000
    return check,measure

def group():
    import test_fanout
    a,b=[3]*2048,[4]*2048
    cases=[[(i,(a,b)[i%2 if f else i//8],1024,None) for i in range(16)] for f in (0,1)]
    e=Engine(EngineConfig())
    def queue():return ContinuousBatcher(e,chunked_prefill=True)
    def check(r):
        fn=lambda q,rows:q.submit_group(rows,route=r)
        out=test_fanout.make()[0](fn)
        for rows in cases:
            q,ref=queue(),queue()
            fn(q,rows)
            for row in rows:ref.submit(*row)
            assert q.export_state()==ref.export_state()
        return out
    def measure(r,f):
        rows=cases[f]
        q=queue()
        t=time.perf_counter_ns()
        q.submit_group(rows,route=r)
        return (time.perf_counter_ns()-t)/1000
    return check,measure

def pages():
    import test_load
    cfg=EngineConfig(max_batch_size=24,prefix_capacity=1,window=64)
    def new():return cache.WindowPages(cfg,torch.device("cpu"),torch.float32)
    page=new().data[0]
    assert page.nbytes==32768
    texts=[]
    for i in range(9):
        x=page.clone()
        x.flatten()[-1]=i+1
        texts.append(snapshot.pack_page(x))
    cases=[[texts[j] for j in ix] for ix in [[0,1]*12,list(range(8))+[8]*16]]
    def check(r):
        for rows in cases:
            ref=new()
            test_load.baseline(rows,ref)
            for f in (False,True):
                p=new()
                snapshot.load_pages(rows,p,route=r,migrating=f)
                assert torch.equal(p.data.view(torch.uint8),ref.data.view(torch.uint8))
                p.data[23].zero_()
                assert torch.equal(p.data[21],ref.data[21])
                for last in ['!',False,rows[0][:-4],snapshot.pack_page(page+float('inf'))]:
                    try:snapshot.load_pages([*rows[:-1],last],new(),route=r,migrating=f)
                    except ValueError:pass
                    else:raise AssertionError('accepted corrupt page')
        return dict(valid=4,invalid=16,independent=True)
    def measure(r,f):
        p=new()
        inputs=[x.encode().decode() for x in cases[f]]
        t=time.perf_counter_ns()
        snapshot.load_pages(inputs,p,route=r,migrating=bool(f))
        return (time.perf_counter_ns()-t)/1000
    return check,measure

def packets():
    import test_tails
    cases=[]
    for f in (0,1):
        rows=[[(3*(i-i//5),128) for i in range(2048)] for _ in range(4)]
        if f:rows[-1][-1]=(rows[-1][-1][0],17)
        cases.append(rows)
    def check(r):
        for f in (False,True):
            fn=lambda rows:timing.batch_gaps(rows,route=r,shrinking=f)
            out=test_tails.make()[0](fn)
            for x in cases:assert fn(x)==(0,0,0,3)
        return dict(per_hint=out,hints=2)
    def measure(r,f):
        t=time.perf_counter_ns()
        timing.batch_gaps(cases[f],route=r,shrinking=bool(f))
        return (time.perf_counter_ns()-t)/1000
    return check,measure

def wave():
    import test_plan
    cases=[([64]+[9]*383,8,127),([64,63]+[65]*3063+[9]*7,8,127)]
    def check(r):
        fn=lambda *args:scheduler.plan_wave(*args,route=r)
        out=test_plan.make()[0](fn)
        assert fn(*cases[0])==tuple(range(8))
        assert fn(*cases[1])==(0,*range(3065,3072))
        return out
    def measure(r,f):
        reps=(16,1)[f]
        x=cases[f]
        t=time.perf_counter_ns()
        for _ in range(reps):scheduler.plan_wave(*x,route=r)
        return (time.perf_counter_ns()-t)/1000/reps
    return check,measure

def probes(n,measure,routes):
    """Counts come from tracing real entry points outside every sample."""
    if n==1:
        fn,needle,expect=cache.PrefixStore.invalidate,'buckets = {}',[0,0,1,1]
    if n==2:
        fn,needle,expect=scheduler.ContinuousBatcher.submit_group,'key = encode_ids(prompt, cfg)',[2,16,2,2]
    if n==3:
        fn,needle,expect=snapshot.load_pages,'raw = b64decode(text, validate=True)',[2,24,2,9]
    if n==4:
        fn,needle,expect=timing.batch_gaps,'diff = stamp - prev',[8188,8187,0,0]
    if n==5:
        fn,needle,expect=scheduler.plan_wave,'item = (costs[i], i)',[0,3071,0,8]
    lines,base=inspect.getsourcelines(fn)
    line=base+next(i for i,x in enumerate(lines) if x.strip()==needle)
    def observed(r,f):
        count=0
        def tracer(frame,event,arg):
            nonlocal count
            if frame.f_code is fn.__code__:
                if event=='line' and frame.f_lineno==line:count+=1
                return tracer
        sys.settrace(tracer)
        try:measure(r,f)
        finally:sys.settrace(None)
        return count/(12 if n==1 else 16 if n==5 and not f else 1)
    out={k:[observed(r,f) for f in [0,1]] for k,r in routes.items()}
    assert out['X']+out['Y']==expect,(out,expect)
    for k,r in routes.items():assert out[k]==[out[r.regular][0],out[r.exception][1]]
    return dict(needle=needle,counts=out)
