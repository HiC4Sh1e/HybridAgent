"""Differential tests and end-to-end handoff on the actual HybridInfer prefix manager."""
from array import array
import random, time, statistics
from hybridinfer import Engine, EngineConfig
from hybridinfer.core.cache import PrefixStore,Cursor
REF=PrefixStore.match
def key(ids):return array("I",ids).tobytes()

def validate(candidate):
    # Correct result object and eviction order. Inserts simulate snapshot.py's direct hydration.
    rng=random.Random(241)
    n=0
    for count in [0,1,2,8,31,128]:
        base=PrefixStore(128,None)
        trial=PrefixStore(128,None)
        for step in range(200):
            if step%40==0:
                items=[(key([2]*(j//3+1)+[j%3]),Cursor(j,j//3+2,None)) for j in range(count)]
                rng.shuffle(items)
                for s in (base,trial):
                    s.entries.clear()
                    s.entries.update(items)
            data=key([2]*rng.randrange(1,54)+[rng.randrange(4)]) if step%10 else key([1])
            expect=REF(base,data)
            got=candidate(trial,data)
            assert got is expect and list(base.entries.items())==list(trial.entries.items())
            n+=1
    for delta in [4,64,140,2048,4096,17000]:
        base=PrefixStore(16,None)
        trial=PrefixStore(16,None)
        for i in range(16):
            buf=bytearray(24576)
            buf[-delta]=i
            buf[-delta+1]=i%5
            raw=bytes(buf)
            base.entries[raw]=Cursor(i,6144,None)
        trial.entries.update(base.entries)
        for query in [*base.entries,bytes([1])*24576]:
            assert REF(base,query) is candidate(trial,query)
            assert list(base.entries)==list(trial.entries)
            n+=1
    return n

def service(fn):
    old=PrefixStore.match
    engine=Engine(EngineConfig(window=8,prefix_capacity=3),packed_decode=True)
    PrefixStore.match=fn
    try:
        p=[i%251 for i in range(6144)]
        for extra in ([],[21],[21,13]):engine.prime(p+extra)
        snap=engine.export_state()
        engine.clear_prefixes()
        engine.import_state(snap)
        hits=engine.admit([p+[21,13,3],p+[21],p+[2]],['a',2,'c'])
        assert hits==[6146,6145,6144]
        engine.prime(p+[6])
        result=engine.decode(1024)
        assert engine.health()
        return hits,result,engine.export_state()
    finally:
        PrefixStore.match=old
        engine.close()

def workload():
    groups=[]
    for c in [8,128]:
        for size in [6144,65536]:
            s=PrefixStore(c,None)
            head=key([8]*(size-4))
            for i in range(c):
                k=head+key([i//2]+[2]*(1+i%2))
                s.entries[k]=Cursor(i,len(k)//4,None)
            ks=list(s.entries)
            seq=[]
            for i in range(40):
                k=ks[(13*i+2)%c]
                seq.append(k if i%10<5 else k+key([3,4]) if i%10<9 else head+key([250,22]))
            groups.append((f'{c}x{size}',s,seq))
    return groups
def execute(fn,groups):
    details={}
    for name,store,queries in groups:
        # Recreate never-hashed query bytes outside time. All methods start with the same LRU order.
        trial=PrefixStore(store.capacity,None)
        trial.entries.update(store.entries)
        items=[memoryview(k).tobytes() for k in queries]
        t=time.perf_counter_ns()
        for k in items:fn(trial,k)
        details[name]=(time.perf_counter_ns()-t)/1000/len(items)
    return statistics.mean(details.values()),details
