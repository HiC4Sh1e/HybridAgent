from hybridinfer.core.timing import delivery_stats
import statistics, time, random
def inputs(n,width,step):
    rng=random.Random(n*width+step)
    count=0
    t=8157123741235
    xs=[]
    while count<n:
        k=min(n-count,rng.randrange(1,width+1)) if width>1 else 1
        t+=rng.randrange(0,step)*13
        count+=k
        xs.append((t,k))
    return xs,xs[0][0]-132000,t+18482,n
def factory(r,allowed,getmodule):
    samples={f'{n}-{width}-{step}':inputs(n,width,step) for n in (1024,32768) for width,step in ((1,120001),(6,16),(10,100000),(256,2))}
    functions={'base':delivery_stats,**{k:getmodule(r,k)['delivery_stats'] for k in allowed}}
    def validate(k):
        count=0
        for args in list(samples.values())+[inputs(n,w,t) for n in [1024,1100,2100,4096,32768] for w in [1,6,71,5000] for t in [1,2,4,90001]]+[([(130015,n)],1,150000,n) for n in (1024,32768)]:
            saved=args[0][:]
            expected=delivery_stats(*args)
            actual=functions[k](*args)
            import struct
            assert list(actual)==list(expected)
            for field in expected:
                if type(expected[field]) is float:
                    assert struct.pack('d',expected[field])==struct.pack('d',actual[field])
            assert saved==args[0] and expected==actual and all(type(x)==type(actual[t]) for t,x in expected.items()),'metric mismatch'
            count+=1
        for n in (1024, 1101, 1102):
            for q in (50,95,99):
                for side in (-1,0,1):
                    import math
                    z=math.ceil(q*(n-1)/100)+side
                    seq=[(17,z+1)]+[(17+100*i,1) for i in range(1,n-z)]
                    args=seq,1,seq[-1][0]+1,n
                    assert functions[k](*args)==delivery_stats(*args),'one-based rank boundary'
                    count+=1
        return f'{count} grouped and boundary records, every field + type + input checked'
    def run(k):
        detail={}
        for name,args in samples.items():
            start=time.perf_counter_ns()
            for _ in range(2):functions[k](*args)
            detail[name]=(time.perf_counter_ns()-start)/2000
        return statistics.mean(detail.values()),detail
    return validate,run
