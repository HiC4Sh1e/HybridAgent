"""Single-worker, variable-length row scheduling on the original local model."""
import time,random,statistics,torch
from hybridinfer import Engine,EngineConfig
API="serve"
def make():
    cfg=EngineConfig(max_batch_size=8,prefill_chunk=1024,window=32)
    prefix=[1,7,2,5]*16384
    tails=[0,31,65,129,513,1025,2049,3073]
    ids={n:prefix+[3+i%20 for i in range(n)] for n in tails}
    ref=Engine(cfg)
    ref.prime(prefix)
    state=ref.export_state()
    gold={}
    for n in tails:
        assert ref.admit([ids[n]],[0])==[65536]
        gold[n]=ref.decode(1024)[0]
        ref.reset()
    ref.close()
    def fresh():
        e=Engine(cfg)
        e.import_state(state)
        return e
    def perform(engine,fn,sizes,full):
        prompts=[ids[n].copy() for n in sizes]
        start=time.perf_counter_ns()
        ans=fn(engine,prompts)
        end=time.perf_counter_ns()
        order=[i[0] for i in ans]
        assert sorted(order)==list(range(8)) and {0,1}.issubset(order[:5]),order
        assert tuple(sorted(engine.active_ids))==tuple(range(8))
        ts=[x[3] for x in ans]
        assert ts==sorted(ts) and start<=ts[0]<=ts[-1]<=end
        for i,token,hits,stamp in ans:
            assert type(token)==int and token==gold[sizes[i]][0] and hits==65536
            assert not engine._active[i].fresh
        if full:
            more=engine.decode(1023)
            assert all(row==gold[sizes[i]][1:] for row,i in zip(more,engine.active_ids))
        assert engine.stats()["sampled_tokens"]==(8*1024 if full else 8)
        assert prompts==[ids[n] for n in sizes]
        engine.reset()
        assert engine.health() and engine.export_state()==state
        dt=[(t-start)/1e6 for t in ts]
        return statistics.mean(dt),dict(tails=sizes,order=order,ms=dt,elapsed=(end-start)/1e6)
    def check(fn):
        e=fresh()
        for case in [tails[::-1],[0]*8,[31,31,513,0,0,3073,65,513]]:
            perform(e,fn,case,True)
        e.close()
        return dict(batch=8,requests=24,output_per_request=1024,earliest_two='in first 5',prefix=65536)
    def run(fn,p):
        e=fresh()
        sizes=tails.copy()
        random.Random(314+p).shuffle(sizes)
        value,detail=perform(e,fn,sizes,True)
        e.close()
        return value,detail
    return check,run
