from hybridinfer import Engine, EngineConfig, ContinuousBatcher
from hybridinfer.core import snapshot as snap
import torch,time,statistics
from copy import deepcopy
API='unpack_page'
baseline=snap.unpack_page
def make():
    generator=torch.Generator().manual_seed(605)
    def create(w,dt):
        t=torch.randn((2,2,2,w,16),generator=generator).to(dt)
        return snap.pack_page(t),t
    samples=[create(w,dt) for dt in (torch.float32,torch.float16,torch.bfloat16) for w in (32,1024)]
    e=Engine(EngineConfig(prefill_chunk=64,window=32,max_batch_size=4),packed_decode=True)
    q=ContinuousBatcher(e,chunked_prefill=True)
    pre=[5,7,2,1]*1536
    e.prime(pre)
    q.submit(1,pre,max_new_tokens=1024)
    q.submit('1',pre+[9]*131,max_new_tokens=1024)
    q.tick()
    state=q.export_state()
    def finish():
        out=[]
        while q.busy:out.extend(q.tick())
        return out
    reference=finish()
    assert len(reference)==2047
    def check(fn):
        checks=0
        for text,t in [*samples,create(32,torch.float64)]:
            alpha='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'
            i=len(text)-3 if text.endswith('==') else len(text)-2
            diff=text[:i]+alpha[alpha.index(text[i]) ^ 1]+text[i+1:]
            for form in [text,text.encode('ascii'),diff,text+'=',text+'==',text[:-1],text+'@','!']:
                try:expected=snap.pack_page(baseline(form,t))
                except ValueError:expected=None
                try:page=fn(form,t)
                except ValueError:
                    assert expected is None
                else:
                    assert page.shape==t.shape and page.dtype==t.dtype and page.is_contiguous()
                    assert snap.pack_page(page)==expected
                    page.zero_()
                    assert snap.pack_page(t)==text and snap.pack_page(fn(text,t))==text
                checks+=1
            for v in (float('nan'),float('inf'),float('-inf')):
                z=t.clone()
                z.view(-1)[-1]=v
                try:fn(snap.pack_page(z),t)
                except ValueError:pass
                else:raise AssertionError('nonfinite accepted')
                checks+=1
        snap.unpack_page=fn
        try:
            g=fn.__globals__['headers']
            q.import_state(state)
            for field in ['page','partial','v','inner','budget']:
                z=deepcopy(state)
                if field=='page':z['engine']['pages'][-1]='bad@'
                if field=='partial':z['partial']['page']='bad@'
                if field=='v':z['version']=2.0
                if field=='inner':z['engine']['version']=True
                if field=='budget':z['prefill_chunk']=64.0
                try:g(z);q.import_state(z)
                except ValueError:pass
                else:raise AssertionError(field+' accepted')
                assert state==q.export_state()
            with torch.no_grad():
                old=e.model.embedding[1,0].clone()
                e.model.embedding[1,0].add_(0.125)
            try:q.import_state(state)
            except ValueError:pass
            else:raise AssertionError('accepted changed decoder')
            finally:
                with torch.no_grad():e.model.embedding[1,0].copy_(old)
            assert q.export_state()==state
            assert finish()==reference
            g(state);q.import_state(state)
            assert finish()==reference and e.health()
        finally:snap.unpack_page=baseline
        return dict(pages=checks,rollback=5,events=2047,retry=True,changed_weight_rejected=True)
    def measure(fn,p):
        dt=[]
        for text,t in samples:
            start=time.perf_counter_ns()
            for _ in range(3):fn(text,t)
            dt.append((time.perf_counter_ns()-start)/3000)
        return sum(a*4+b for a,b in zip(dt[::2],dt[1::2]))/15,dt
    return check,measure
