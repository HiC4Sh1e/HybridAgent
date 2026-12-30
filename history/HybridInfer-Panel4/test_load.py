import time,torch
from hybridinfer import ContinuousBatcher,Engine,EngineConfig
from hybridinfer.core import snapshot as snap
from hybridinfer.core.cache import WindowPages
API='load_pages'

def baseline(encoded,pool):
    if len(encoded)>pool.capacity:raise ValueError()
    for i,x in enumerate(encoded):
        pool.data[i].copy_(snap.unpack_page(x,pool.data[i]))

def make():
    def new(n,size,dtype=torch.float32):
        cfg=EngineConfig(max_batch_size=n,prefix_capacity=1,window=size//512)
        return WindowPages(cfg,torch.device('cpu'),dtype)
    def case(n,k,u):
        pool=new(n,k)
        assert pool.data[0].nbytes==k
        texts=[snap.pack_page(pool.data[0]+i+0.25) for i in range(u)]
        return [texts[i%u] for i in range(n)],pool
    cases=[case(*v) for v in [(1,4096,1),(8,16384,8),(24,16384,3),(32,65536,2)]]
    def check(fn):
        checks=0
        for dt in [torch.float32,torch.float16,torch.bfloat16,torch.float64]:
            p=new(8,4096,dt)
            x=snap.pack_page(p.data[0]+1.5)
            for last in [x,x.encode(),x+'=',x[:-3]+'B==',x[:-4],x+'!',snap.pack_page(p.data[0]+float('inf')),snap.pack_page(p.data[0]+float('nan'))]:
                texts=[x,x.encode(),last]
                p=new(8,4096,dt);q=new(8,4096,dt)
                p.data.fill_(2);q.data.fill_(2)
                try:baseline(texts,q)
                except ValueError:
                    try:fn(texts,p)
                    except ValueError:pass
                    else:raise AssertionError('malformed page')
                else:
                    assert fn(texts,p) is None
                    assert torch.equal(p.data.view(torch.uint8),q.data.view(torch.uint8))
                    p.data[0].zero_()
                    assert torch.equal(p.data[1],q.data[1])
                    assert not any(p.refs)
                checks+=1
            try:fn([x]*10,p)
            except ValueError:pass
            else:raise AssertionError('overflow')
        import inspect
        src=inspect.getsource(snap.prepare_state)
        i=src.index('    for i, data in enumerate')
        j=src.index('    def restore',i)
        env=dict(vars(snap),load_pages=fn)
        exec(src[:i]+'    load_pages(state["pages"],pool)\n'+src[j:],env)
        old=snap.prepare_state
        try:
            snap.prepare_state=env['prepare_state']
            for mode in [False,True]:
                e=Engine(EngineConfig(prefill_chunk=4),packed_decode=True)
                q=ContinuousBatcher(e,chunked_prefill=mode)
                e.prime([1,2])
                q.submit(1,[1,2],1024);q.submit(2,[2]*13,1024)
                q.tick();q.tick()
                s=q.export_state()
                q.import_state(s)
                ev=q.tick()
                q.import_state(s)
                bad=q.export_state()
                bad['engine']['pages'][-1]='!'
                pages=e.pages
                try:q.import_state(bad)
                except ValueError:pass
                else:raise AssertionError('late corruption')
                assert q.export_state()==s and e.pages is pages and e.health()
                assert q.tick()==ev
                q.import_state(s)
                assert q.tick()==ev
                e.close()
        finally:snap.prepare_state=old
        return dict(pages=checks,modes=2,rollback=True)
    def measure(fn,p):
        stats=[]
        with torch.inference_mode():
            for (texts,pool),n in zip(cases,[16,3,2,1]):
                rows=[[s.encode().decode() for s in texts] for _ in range(n)]
                pools=[new(len(texts),pool.data[0].nbytes) for _ in range(n)]
                t=time.perf_counter_ns()
                for encoded,fresh in zip(rows,pools):fn(encoded,fresh)
                stats.append((time.perf_counter_ns()-t)/(1000*n))
        return sum(i*x/10 for i,x in enumerate(stats,1)),stats
    return check,measure
