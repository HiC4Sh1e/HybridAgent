import time,statistics,torch
from hybridinfer import Engine,EngineConfig
def factory(r,allowed,getmodule):
    from dispatch import read
    chunks={'base':1024}
    chunks.update({s:int(read(r/'implementation'/s/'proposal.json')['policy']['chunk']) for s in allowed})
    prefix=[4,7,3,2]*16384
    tails=(65,257,1025,3073)
    prompts={n:prefix+([32+i%31 for i in range(n)]) for n in tails}
    ref=Engine(EngineConfig())
    try:
        ref.prime(prefix)
        state=ref.export_state()
        gold={}
        for n,q in prompts.items():
            assert ref.admit([q],[0])==[65536]
            gold[n]=ref.decode(1024)[0]
            ref.reset()
    finally:ref.close()
    engines={}
    def check(k):
        x=Engine(EngineConfig(prefill_chunk=chunks[k]))
        engines[k]=x
        x.import_state(state)
        for n,q in prompts.items():
            assert x.admit([q],[0])==[65536]
            tokens=x.step()+x.decode(1023)[0]
            assert tokens==gold[n],'output mismatch'
            x.reset()
            assert x.export_state()==state and x.health()
        return f'chunk {chunks[k]}, exact first token and 4 x 1024 full output matches, reference snapshot invariant'
    def run(k):
        x=engines[k]
        observations={}
        for n,q in prompts.items():
            begin=time.perf_counter_ns()
            hits=x.admit([q],[0])
            first=x.step()
            observations[str(n)]=(time.perf_counter_ns()-begin)/1e6
            assert first==gold[n][:1] and hits==[65536]
            x.reset()
        return statistics.mean(observations.values()),observations
    return check,run
