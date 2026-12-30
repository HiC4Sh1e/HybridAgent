from hybridinfer import Engine,EngineConfig,ContinuousBatcher
from collections import OrderedDict
import statistics,time
API='cancel_many'
def baseline(q,ids):
    return [q.cancel(i) for i in ids]
def make():
    def check(fn):
        cases=0
        single=ContinuousBatcher(Engine(EngineConfig()))
        single.submit(1,[1],max_new_tokens=1024)
        binding=fn.__globals__['cancel']
        try:binding(single,True)
        except TypeError:pass
        else:raise AssertionError('boolean single cancellation')
        assert 1 in single.pending and binding(single,1)
        single.engine.close()
        for packed in [False,True]:
            def create():
                e=Engine(EngineConfig(max_batch_size=4,prefill_chunk=32),packed_decode=packed)
                q=ContinuousBatcher(e,chunked_prefill=True)
                p=[1,7,3,2]*1536
                e.prime(p)
                for i,n in [(0,0),(1,0),('1',160),(3,9),(4,8)]:
                    q.submit(i,p+[i if type(i)==int else 5]*n,max_new_tokens=1024)
                q.tick();q.tick()
                assert q._partial and len(q.running)==2
                return q
            for sequence in [(3,3,5,1),('1',0,0,4),(4,'1',1,3,0),()]:
                q=create()
                ctrl=create()
                def broken():
                    yield 1
                    raise LookupError('source')
                for invalid,kind in [([0,True],TypeError),([3,1.],TypeError),([1,[]],TypeError),(broken(),LookupError)]:
                    cur=q._partial
                    dirty=q.engine._packed
                    try:fn(q,iter(invalid))
                    except kind:pass
                    else:raise AssertionError('invalid transaction accepted')
                    assert q._partial is cur and q.engine._packed is dirty
                    assert list(q.pending)==['1',3,4] and list(q.running)==[0,1]
                    cases+=1
                ans=fn(q,iter(sequence))
                assert ans==baseline(ctrl,sequence) and all(type(v)==bool for v in ans)
                assert q.export_state()==ctrl.export_state()
                while ctrl.busy:
                    assert ctrl.tick()==q.tick()
                assert not q.busy and q.engine.health()
                for x in (q,ctrl):x.engine.close()
        return dict(rejections=cases,online=8,max_new_tokens=1024)
    cases=[]
    e=Engine(EngineConfig())
    for n in (64,1024):
        template=ContinuousBatcher(e)
        for i in range(n):template.submit(i,[2],max_new_tokens=1024)
        table=template.pending
        for m in (1,8,64):
            keys=[(i//2 if i%2==0 else n+1 if i%4==1 else 0) for i in range(m)]
            cases.append((n,m,table,keys))
    def measure(fn,p):
        detail={}
        for n,m,table,ids in cases:
            qs=[ContinuousBatcher(e) for _ in range(32)]
            for i,q in enumerate(qs):q.pending=table.copy()
            t=time.perf_counter_ns()
            for i,q in enumerate(qs):
                fn(q,ids if m!=1 or i%2==0 else (n,))
            detail[str(n)+'/'+str(m)]=(time.perf_counter_ns()-t)/32000
        return statistics.mean(detail.values()),detail
    return check,measure
