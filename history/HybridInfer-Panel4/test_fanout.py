from hybridinfer import Engine,EngineConfig,ContinuousBatcher
import time
API='submit_group'
def make():
    def case(n,k,same):
        items=[23]*k
        if same==2:items=tuple(items)
        return [(i,items if same else items.copy(),1024,None) for i in range(n)]
    scenarios=[case(1,64,0),case(8,1024,2),case(8,4096,0),case(8,16384,1)]
    e=Engine(EngineConfig())
    def check(fn):
        class Child(int):pass
        checks=0
        for chunk in [False,True]:
            a=Engine(EngineConfig(prefill_chunk=4,max_batch_size=4),packed_decode=True)
            b=Engine(a.config,packed_decode=True)
            q=ContinuousBatcher(a,chunked_prefill=chunk)
            ref=ContinuousBatcher(b,chunked_prefill=chunk)
            q.submit('live',[3,4],1024)
            q.submit('old',[4]*19,1024)
            q.tick();q.tick()
            snap=q.export_state()
            ref.import_state(snap)
            def stream():
                yield (10,[2],1024,None)
                raise RuntimeError('origin')
            for bad in [True,0.,'old','live',10]:
                try:fn(q,[(10,[2],1024,None),(bad,[2],1024,None)])
                except (ValueError,TypeError):pass
                else:raise AssertionError('bad id')
                assert q.export_state()==snap
                checks+=1
            for bad in [[1,True],[],[Child(2)],[-1],[256],[1.],bytes(4),[2**60]]:
                try:fn(q,[(10,[2],1024,None),(11,bad,1024,None)])
                except (ValueError,TypeError):pass
                else:raise AssertionError('bad prompt')
                assert q.export_state()==snap
                checks+=1
            for rid,count,stop in [('old',1024,None),(5,True,None),(5,0,None),(5,2**25,None),(5,1024,True),(5,1024,256)]:
                try:fn(q,[(10,(2,),1024,None),(rid,[2],count,stop)])
                except (ValueError,TypeError):pass
                else:raise AssertionError('late invalid limit')
                assert q.export_state()==snap
                checks+=1
            try:fn(q,stream())
            except RuntimeError as ex:assert str(ex)=='origin'
            else:raise AssertionError('iterator')
            assert q.export_state()==snap
            def nested():
                yield (10,[2],1024,None)
                fn(q,[])
            try:fn(q,nested())
            except RuntimeError:pass
            else:raise AssertionError('recursive submit')
            assert q.export_state()==snap
            checks+=1
            def stream2():
                x=[1,2]
                yield (10,x,1024,255)
                x.append(3)
                yield ('10',x,1024,None)
                x.clear()
            assert fn(q,stream2()) is None
            ref.submit(10,[1,2],1024,255);ref.submit('10',[1,2,3],1024)
            assert q.export_state()==ref.export_state()
            rows=case(8,64,1)
            fn(q,rows)
            for r in rows:ref.submit(*r)
            rows[0][1].clear()
            for rid in range(7):assert q.cancel(rid)==ref.cancel(rid)
            assert q.export_state()==ref.export_state()
            q.import_state(q.export_state())
            while ref.busy:assert q.tick()==ref.tick()
            assert not q.busy and a.health()
            a.close();b.close()
        return dict(rejected=checks+2,modes=2,requests=10)
    def measure(fn,p):
        stats=[]
        for rows,n in zip(scenarios,[32,6,1,1]):
            qs=[ContinuousBatcher(e,chunked_prefill=True) for _ in range(n)]
            t=time.perf_counter_ns()
            for q in qs:fn(q,rows)
            stats.append((time.perf_counter_ns()-t)/(1000*n))
        return sum(i*x/10 for i,x in enumerate(stats,1)),stats
    return check,measure
