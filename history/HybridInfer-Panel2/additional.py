"""Post-seal CPU contract checks. No campaign scores or timing are overwritten."""
from prepare import *
from dispatch import _write
from measure import verify
import runpy
sys.path.insert(0,str(root/'source'))
import torch,random
from hybridinfer import Engine,EngineConfig,ContinuousBatcher
from hybridinfer.core.cache import WindowPages,Cursor
from collections import OrderedDict
from array import array
torch.set_num_threads(1)
torch.set_num_interop_threads(1)
def index(C):
    pool=WindowPages(EngineConfig(max_batch_size=8,prefix_capacity=160),'cpu',torch.float32)
    ids=[pool.acquire() for _ in range(150)]
    checks=[]
    for style in ['head','middle','tail']:
        keys=[]
        for i in range(128):
            n=(1024 if i%2==0 else 16384)
            a=array('I',[2])*n
            a[{'head':0,'middle':n//2,'tail':-1}[style]]=i+10
            keys.append(a.tobytes())
        c=[Cursor(ids[i],len(k)//4,None) for i,k in enumerate(keys)]
        s=C(128,pool)
        ref=OrderedDict()
        for i,k in enumerate(keys):
            s.remember(i//16,k,c[i])
            ref[(i//16,k)]=c[i]
        rng=random.Random(329)
        found=0
        for j in range(1500):
            i=rng.randrange(128);k=keys[i];t=i//16
            if j%125==0:
                s.revoke(t)
                for x in list(ref):
                    if x[0]==t:del ref[x]
            elif j%5==0:
                s.remember(t,k,c[i])
                ref.setdefault((t,k),c[i]);ref.move_to_end((t,k))
                if len(ref)>128:ref.popitem(last=False)
            else:
                q=memoryview(k).tobytes() if j%4==0 else k+b'xxxx' if j%4!=1 else bytes([11])*len(k)
                hit=max((key for name,key in ref if name==t and q.startswith(key)),key=len,default=None)
                actual=s.match(t,q)
                assert actual is (None if hit is None else ref[t,hit])
                if hit is not None:ref.move_to_end((t,hit));found+=1
            exp=[int(i<150) for i in range(pool.capacity)]
            for cur in ref.values():exp[cur.page]+=1
            assert exp==pool.refs
        for t in range(8):s.revoke(t)
        checks.append(found)
    return dict(matches=checks,comparisons=3600)
def queue(C):
    q=C(512)
    for i in range(500):
        t=q.submit(i,bool(i%4),i)
        assert not q.cancel(i,bool(t))
    for i in range(5000):
        j=q.submit(-1,True,None)
        assert not q.cancel(-1,True)
        assert q.cancel(-1,j)
        k=q.take()[0]
        q.submit(k,bool((i+1)%4),i)
    assert len({q.take()[0] for i in range(500)})==500 and q.take() is None
    return dict(operations=20500,extra_bad_tickets=5500,drained=500)
def restore(C):
    def make():return ContinuousBatcher(Engine(EngineConfig(max_batch_size=4,prefill_chunk=64),packed_decode=True),chunked_prefill=True)
    q=make()
    p=[2,1,7,3]*1536
    q.engine.prime(p)
    for i,j in [(0,0),('0',191),(2,16)]:q.submit(i,p+[4]*j,max_new_tokens=1024)
    q.tick()
    v=q.export_state()
    def remaining(x):
        rows=[]
        while x.pending or x.running:rows.extend(x.tick())
        assert x.engine.health()
        return rows
    gold=remaining(q)
    q.engine.close()
    w=C(make(),0)
    for g in range(1,7):
        assert w.install(g,v) and w.generation==g
        assert remaining(w.current)==gold
    w.current.engine.close()
    return dict(generations=6,events_per_generation=len(gold))
for i,(fn,name) in enumerate([(index,'Store'),(queue,'Queue'),(restore,'Switch')],1):
    r=study/'rounds'/f'r{i:03}'
    verify(r)
    evidence={s:fn(runpy.run_path(str(r/'implementation'/s/'candidate.py'))[name]) for s in 'AB'}
    _write(Path('records')/f'extra{i}.json',evidence)
    print(i,evidence,flush=True)
