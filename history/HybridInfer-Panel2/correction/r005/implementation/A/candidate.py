from time import perf_counter_ns

def serve(engine,prompts):
    key=lambda i:(len(prompts[i]),i)
    rest=sorted(range(2,8),key=key)
    schedule=sorted([0,1]+rest[:3],key=key)+rest[3:]
    output=[]
    for i in schedule:
        row=prompts[i]
        hits=engine.admit([row],[i])[0]
        cursor=engine._active[i]
        assert cursor.fresh
        token=int(cursor.anchor.item())
        cursor.fresh=False
        engine._counters['sampled_tokens']+=1
        output.append((i,token,hits,perf_counter_ns()))
    return output
