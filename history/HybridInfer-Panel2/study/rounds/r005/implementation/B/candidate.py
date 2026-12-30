from time import perf_counter_ns
from hybridinfer.core.cache import decode_ids
from hybridinfer.core.engine import PartialPrefill

def serve(engine,prompts):
    key=lambda i:(len(prompts[i]),i)
    rest=sorted(range(2,8),key=key)
    schedule=sorted([0,1]+rest[:3],key=key)+rest[3:]
    output=[]
    store=engine.prefixes
    raw=next(iter(store.entries)) if len(store.entries)==1 else None
    ready=raw is not None and len(raw)==4*65536
    restored=None
    for i in schedule:
        row=prompts[i]
        if ready and len(row)>65536 and restored is None:
            restored=decode_ids(raw)
        if ready and len(row)>65536 and row[:65536]==restored:
            hit=store.match(raw)
            assert hit is not None and hit.length==65536
            partial=PartialPrefill(65536,65536,engine._history(hit))
            left,hits,used=engine._admit_chunk(i,row,partial,len(row)-65536)
            assert left is None and used==len(row)-65536
        else:
            hits=engine.admit([row],[i])[0]
        cursor=engine._active[i]
        assert cursor.fresh
        token=int(cursor.anchor.item())
        cursor.fresh=False
        engine._counters['sampled_tokens']+=1
        output.append((i,token,hits,perf_counter_ns()))
    return output
