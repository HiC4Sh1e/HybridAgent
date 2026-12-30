"""Same order, same cursor identity, same snapshots."""
import random,time,statistics
from array import array
from hybridinfer import Engine,EngineConfig
from hybridinfer.core.cache import PrefixStore,Cursor
API="match_many"
def baseline(store,keys):
    return [store.match(k) for k in keys]
def key(ids):return array('I',ids).tobytes()
def group(cap,size,style):
    store=PrefixStore(cap,None)
    for i in range(cap):
        a=array('I',[2])*(size-i%3)
        a[{'early':1,'middle':size//2,'late':-1}[style]]=i+5
        store.entries[a.tobytes()]=Cursor(i,len(a),None)
    return store
def engine_check(fn):
    e=Engine(EngineConfig(max_batch_size=8,prefix_capacity=3))
    p=[1,2,3,4]*1536
    for a in [[],[1],[1,2]]:e.prime(p+a)
    snap=e.export_state();e.clear_prefixes();e.import_state(snap)
    q=[p+[1],p,p+[1],p+[1,2,3],p+[3],p,p+[1],p+[1]]
    e.prefixes.match_many=fn.__get__(e.prefixes)
    import hybridinfer.core.engine as module
    # Use the actual admit logic, instrumenting only the batch lookup on the isolated engine.
    import inspect,textwrap
    src=textwrap.dedent(inspect.getsource(module.Engine.admit))
    assert '[self.prefixes.match(key) for key in keys]' in src
    scope=vars(module).copy()
    exec(src.replace('[self.prefixes.match(key) for key in keys]','self.prefixes.match_many(keys)'),scope)
    hits=scope['admit'](e,q,list(range(8)))
    e.prime(p+[5])
    answers=e.decode(1024)
    assert e.health()
    state=e.export_state()
    e.close()
    return hits,answers,state
def make():
    ref=engine_check(baseline)
    def check(fn):
        rng=random.Random(47)
        checked=0
        for n in [0,1,8,16,128]:
            x=PrefixStore(n,None);y=PrefixStore(n,None)
            for i in range(n):
                k=key([1,2,3]+[i%64]+[2]*(63+i//64))
                x.entries[k]=Cursor(i,len(k)//4,None)
            y.entries.update(x.entries)
            pool=list(x.entries) or [bytes(4)]
            if n>1:
                batches=[[pool[0],pool[1],pool[0]]]
            else:batches=[]
            batches+=[[],*[[rng.choice(pool)+rng.choice([b'',bytes(4)]) if rng.random()<.8 else bytes(280) for j in range(rng.choice([1,4,8]))] for i in range(200)]]
            for batch in batches:
                rows=baseline(x,batch);other=fn(y,batch)
                assert len(rows)==len(other) and all(a is b for a,b in zip(rows,other))
                assert list(x.entries)==list(y.entries)
                checked+=1
        assert engine_check(fn)==ref
        return {'batches':checked,'full_tokens':8192,'snapshot':True}
    cases=[]
    for cap in [8,128]:
        for size in [6144,16384]:
            for style in ['early','middle','late']:
                x=group(cap,size,style)
                keys=list(x.entries)
                for width in [1,8]:
                    rows=[]
                    for j in range(64):
                        row=[]
                        for i in range(width):
                            z=j*width+i
                            k=keys[(z*17+1)%cap]
                            row.append(k if z%4<2 else k+bytes(8) if z%4==2 else k[:-4]+bytes([248])*4)
                        rows.append(row)
                    cases.append((f'{cap}/{size}/{style}/{width}',x,rows))
    def measure(fn,pair):
        stats={}
        for name,base,rows in cases:
            x=PrefixStore(base.capacity,None)
            x.entries.update(base.entries)
            batches=[[memoryview(k).tobytes() for k in row] for row in rows]
            start=time.perf_counter_ns()
            for row in batches:fn(x,row)
            stats[name]=(time.perf_counter_ns()-start)/64000
        return statistics.mean(stats.values()),stats
    return check,measure
