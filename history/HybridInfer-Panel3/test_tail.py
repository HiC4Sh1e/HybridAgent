import time,statistics
from hybridinfer import Engine,EngineConfig,ContinuousBatcher
API='build'
def baseline(cfg,packed):
    return ContinuousBatcher(Engine(cfg,packed_decode=packed),chunked_prefill=True)
def make():
    p=[1,5,7,3]*4096
    other=[9,2,6,3]*4096
    def create(n,packed,fn=baseline):
        return fn(EngineConfig(max_batch_size=n,prefill_chunk=64),packed)
    q=create(8,False)
    for prefix in (other,p):q.engine.prime(prefix)
    snap=q.export_state()
    q.engine.close()
    def prep(n,mode,packed,fn):
        x=create(n,packed,fn)
        x.import_state(snap)
        lengths=[64]+[0]*(n-1)
        if mode==1:lengths[1]=5
        if mode==2:lengths[2]=135
        for i,j in enumerate(lengths):
            x.submit(i,(other if i>0 and j else p)+[8]*j,max_new_tokens=1024)
        return x
    def check(fn):
        expected={}
        for name,prompt in enumerate([p,p+[8]*64,other+[8]*5,other+[8]*135]):
            q=create(8,False)
            q.import_state(snap)
            q.engine.admit([prompt],[0])
            expected[name]=q.engine.decode(1024)[0]
            q.engine.close()
        for packed in [False,True]:
            for mode in range(3):
                q=prep(4,mode,packed,fn)
                outputs=[[] for i in range(4)]
                first=q.tick()
                assert [t.request_id for t in first]==list(range((4,1,2)[mode]))
                assert q.engine.stats()['prefill_tokens']==64 and q._partial is None
                assert list(q.engine.prefixes.entries)==[__import__('hybridinfer.core.cache',fromlist=['encode_ids']).encode_ids(k,q.engine.config) for k in [other,p]]
                for t in first:outputs[t.request_id].append(t.token_id)
                saved=q.export_state()
                q.import_state(saved)
                while q.busy:
                    for t in q.tick():outputs[t.request_id].append(t.token_id)
                assert outputs==[expected[i] for i in [(1,0,0,0),(1,2,0,0),(1,0,3,0)][mode]]
                assert q.engine.health()
                q.engine.close()
        # Interrupt a pending continuation, cancel one shared row and reuse its id.
        for packed in (False,True):
            q=prep(4,2,packed,fn)
            first=q.tick()
            assert q.cancel(1)
            q.submit(1,p,max_new_tokens=1024)
            q.import_state(q.export_state())
            out={0:[first[0].token_id],1:[],2:[],3:[]}
            while q.busy:
                for t in q.tick():out[t.request_id].append(t.token_id)
            assert list(out.values())==[expected[i] for i in (1,0,3,0)]
            assert q.engine.health() and sum(q.engine.pages.refs)==2
            q.engine.close()
        return dict(restore=8,tokens=32768,cancel_reuse=2,modes=['hit','blocking','partial'])
    def measure(fn,pair):
        stats={}
        for n in [4,8]:
            for mode in range(3):
                q=prep(n,mode,pair%2==0,fn)
                start=time.perf_counter_ns()
                events=q.tick()
                dt=(time.perf_counter_ns()-start)/1e6
                if fn is not baseline:assert len(events)==(n,1,2)[mode]
                stats[str(n)+'/'+str(mode)]=dt
                q.engine.close()
        return statistics.mean(stats.values()),stats
    return check,measure
