"""Exercise a real live partial prefill and retries on HybridInfer CPU."""
from hybridinfer import Engine,EngineConfig,ContinuousBatcher
from copy import deepcopy
from time import perf_counter_ns
import torch
API='Switch'
def make():
    def create():
        return ContinuousBatcher(Engine(EngineConfig(max_batch_size=4,window=32,prefill_chunk=64),packed_decode=True),chunked_prefill=True)
    x=create()
    prefix=[2,1,7,3]*1536
    x.engine.prime(prefix)
    for k,tail in [(0,0),('0',191),(2,16)]:x.submit(k,prefix+[4]*tail,max_new_tokens=1024)
    head=x.tick()
    assert len(head)==1
    v=x.export_state()
    assert v['partial']['offset']==6208 and v['partial']['hits']==6144
    def finish(q):
        traces=[]
        while q.running or q.pending:
            traces.extend(q.tick())
        assert q.engine.health()
        return traces
    ref=finish(x)
    assert len(ref)==3071
    x.engine.close()
    def corrupt(part):
        z=deepcopy(v)
        if part=='end':z['engine']['pages'][-1]='bad!'
        if part=='partial':z['partial']['page']='bad!'
        if part=='float':z['prefill_chunk']=64.0
        if part=='bool':z['engine']['version']=True
        if part=='outer':z['version']=2.0
        if part=='row':z['pending'][-1]['id']=0
        return z
    bad=corrupt('end')
    last=corrupt('partial')
    def check(S):
        q=create()
        q.import_state(deepcopy(v))
        w=S(q,0)
        for tag in ['end','partial','float','bool','outer','row']:
            assert w.install(1,corrupt(tag)) is False,tag
            assert w.generation==0 and w.current.export_state()==v,tag
        for invalid in (0,True,-1,1.,'1'):
            assert w.install(invalid,v) is False,'generation'
            assert w.generation==0 and w.current.export_state()==v
        assert finish(w.current)==ref,'old path changed'
        retry=deepcopy(v)
        assert w.install(1,retry) is True and w.generation==1
        retry['pending'][0]['token_ids'][-1]=70
        retry['engine']['pages'].clear()
        assert w.current.export_state()==v
        assert not w.install(1,v) and w.generation==1
        assert finish(w.current)==ref,'new path changed'
        # Original accepts a byte-identical trailing-bit representation.
        t=deepcopy(v)
        text=t['engine']['pages'][0]
        alpha='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'
        j=len(text)-(3 if text.endswith('==') else 2)
        t['engine']['pages'][0]=text[:j]+alpha[alpha.index(text[j])^1]+text[j+1:]
        q0=create()
        q0.import_state(t)
        assert q0.export_state()==v
        q0.engine.close()
        assert w.install(2,t) is True and w.current.export_state()==v,'legacy'
        w.current.engine.close()
        return dict(ref_events=len(ref),requests=3,per_request=1024,failed_attempts=11,partial=6208,legacy=True)
    def run(S,p):
        q=create()
        q.import_state(v)
        w=S(q,0)
        seq=[(1,v),(2,v),(1,v),(3,bad),(3,v),(4,v),(4,v),(5,last),(5,v),(6,v)]
        t=perf_counter_ns()
        rs=[w.install(g,d) for g,d in seq]
        elapsed=(perf_counter_ns()-t)/1e7
        assert rs==[True,True,False,False,True,True,False,False,True,True] and w.generation==6 and w.current.export_state()==v
        w.current.engine.close()
        return elapsed,dict(attempts=10,commits=sum(rs))
    return check,run
