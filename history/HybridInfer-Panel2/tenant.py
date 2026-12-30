from hybridinfer.core.cache import WindowPages,Cursor
from hybridinfer import EngineConfig
from collections import OrderedDict
from array import array
import torch,random,time
API='Store'
def make():
    pool=WindowPages(EngineConfig(max_batch_size=8,prefix_capacity=160),'cpu',torch.float32)
    ids=[pool.acquire() for _ in range(150)]
    def check(cls):
        n=0
        for cap in [0,1,7,127]:
            s=cls(cap,pool)
            reference=OrderedDict()
            rng=random.Random(104)
            tenant=[1,'1','a',-1,5,'b']
            def verify():
                exp=[int(i<len(ids)) for i in range(pool.capacity)]
                for cursor in reference.values():exp[cursor.page]+=1
                assert pool.refs==exp
            for i in range(1800):
                t=rng.choice(tenant)
                k=bytes([rng.randrange(3)])*4+bytes(4*rng.randrange(0,7))+bytes([rng.randrange(3)])*4
                c=Cursor(ids[i%39],len(k)//4,torch.tensor(1))
                if i%2==0:
                    s.remember(t,k,c)
                    if cap:
                        reference.setdefault((t,k),c)
                        reference.move_to_end((t,k))
                        if len(reference)>cap:reference.popitem(last=False)
                elif i%59==0:
                    s.revoke(t)
                    for item in list(reference):
                        if item[0]==t:del reference[item]
                else:
                    v=k+bytes(4*(i%4))
                    hit=max((key for name,key in reference if name==t and v.startswith(key)),key=len,default=None)
                    actual=s.match(t,v)
                    assert actual is (None if hit is None else reference[t,hit])
                    if hit is not None:reference.move_to_end((t,hit))
                verify();n+=1
            for f in [lambda:s.remember(True,k,c),lambda:s.revoke(True),lambda:s.match(True,k)]:
                try:f()
                except ValueError:pass
                else:raise AssertionError('invalid tenant accepted')
                verify()
            for t in tenant:s.revoke(t)
            reference.clear();verify()
        return dict(events=n,invalid=12,refs='exact per event',capacity=[0,1,7,127])
    def workload(style):
        keys=[]
        for i in range(128):
            n=(1024 if i%2==0 else 16384)
            a=array('I',[2])*n
            a[{'head':0,'middle':n//2,'tail':-1}[style]]=i+10
            keys.append(a.tobytes())
        c=[Cursor(ids[i],len(k)//4,None) for i,k in enumerate(keys)]
        rows=[(0,i//16,keys[i],c[i]) for i in range(128)]
        rng=random.Random(329)
        for j in range(1500):
            i=rng.randrange(128);k=keys[i];t=i//16
            if j%125==0:rows.append((2,t,None,None))
            elif j%5==0:rows.append((0,t,k,c[i]))
            else:rows.append((1,t,memoryview(k).tobytes() if j%4==0 else k+b'xxxx' if j%4!=1 else bytes([11])*len(k),None))
        return rows
    groups={mode:workload(mode) for mode in ['head','middle','tail']}
    def measure(cls,p):
        stats={}
        for mode,rows in groups.items():
            t0=time.perf_counter_ns()
            s=cls(128,pool)
            hits=0
            for op,t,k,v in rows:
                if op==1:hits+=s.match(t,k) is not None
                elif not op:s.remember(t,k,v)
                else:s.revoke(t)
            elapsed=(time.perf_counter_ns()-t0)/1000/len(rows)
            for t in range(8):s.revoke(t)
            assert sum(pool.refs)==150 and hits>0
            stats[mode]=dict(us=elapsed,hits=hits)
        return sum(d['us'] for d in stats.values())/len(stats),stats
    return check,measure
