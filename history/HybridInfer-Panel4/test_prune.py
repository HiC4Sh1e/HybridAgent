from collections import OrderedDict
from array import array
from types import SimpleNamespace
from hybridinfer import Engine,EngineConfig
from hybridinfer.core.cache import PrefixStore,encode_ids,WindowPages
import time, random

API='invalidate'
def build(n,m,length,loc):
    def base(i):
        a=array('I',[1])*length
        a[loc]=i+1
        return a.tobytes()
    keys=[base(i%m if i<n//4 else m+i)+i.to_bytes(4,'little') for i in range(n)]
    random.Random(4721).shuffle(keys)
    return OrderedDict((k,SimpleNamespace(page=i)) for i,k in enumerate(keys)),[base(i) for i in range(m)]
def store(src):
    pages=WindowPages.__new__(WindowPages)
    pages.refs=[1]*len(src);pages.free=[]
    s=PrefixStore(len(src),pages)
    s.entries=src.copy()
    return s
def make():
    cases=[build(*t) for t in [(32,1,128,-1),(128,16,1024,0),(256,32,4096,2048),(512,64,4096,-1)]]
    def check(fn):
        count=0
        for src,roots in cases:
            tests=[roots,roots[::-1],roots*2,roots[:1]*9,[],roots+[roots[0][:4]],roots+[b'x'*4]]
            # Same probe but wrong full key.
            tests.append([r[:8]+b'1234'+r[12:] for r in roots]+roots[:1])
            for rs in tests:
                q=store(src)
                expected=[k for k in src if k.startswith(tuple(rs))]
                assert fn(q,rs)==expected
                assert list(q.entries)==[k for k in src if k not in set(expected)]
                assert sorted(q.pages.free)==sorted(src[k].page for k in expected) and sum(q.pages.refs)==len(src)-len(expected) and not q.evictions
                count+=1
        e=Engine(EngineConfig(prefix_capacity=4))
        for ids in [[1],[1,2],[1,3],[3,4]]:e.prime(ids)
        e.admit([[1,2],[3,4]],[0,1])
        p=e.prefixes
        for key in [[1,3],[1],[1,3]]:p.match(encode_ids(key,e.config))
        state=e.export_state()
        ref=e.decode(1024)
        e.import_state(state);p=e.prefixes
        k=encode_ids([1],e.config)
        for bad in [(),[k,b''],[k,b'x'],[k,bytearray(k)],[k,None]]:
            try:fn(p,bad)
            except ValueError:pass
            else:raise AssertionError('bad root')
            assert state==e.export_state()
        expected=[x for x in p.entries if x.startswith(k)]
        assert fn(p,[k,k+bytes(4),k])==expected
        assert e.health()
        e.import_state(e.export_state())
        assert e.decode(1024)==ref
        e.close()
        return dict(differential=count,invalid=5,restored_tokens=2048)
    def measure(fn,p):
        stats=[]
        for (src,roots),n in zip(cases,[40,10,4,2]):
            rows=[(store(src),[memoryview(r).tobytes() for r in roots]) for _ in range(n)]
            t=time.perf_counter_ns()
            for q,rs in rows:fn(q,rs)
            stats.append((time.perf_counter_ns()-t)/(1000*n))
        return sum(i*x/10 for i,x in enumerate(stats,1)),stats
    return check,measure
