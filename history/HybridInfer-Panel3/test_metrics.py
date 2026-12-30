import time,statistics,random
from hybridinfer.core.timing import delivery_stats as baseline
API='delivery_stats'
def make():
    rng=random.Random(3001)
    def seq(n,k):
        rows=[]
        t=0
        while n > 0:
            t+=rng.choice([0,70,777,rng.randrange(800000)])
            rows.append((t,min(n,k)))
            n-=k
        return rows
    cases=[(seq(n,k),n) for n in [1024,32768] for k in [1,4,128]]
    def check(fn):
        rng.seed(41204)
        tests=[*cases,([(1,1)],1),([(1,1024)],1024),([(3,13),(3,14),(4,1)],28)]
        for i in [9,10,11,99,100,101,199,200,201]:
            rows=[(0,i),(16,1)]
            tests.append((rows,i+1))
        for i in range(170):
            n=rng.randrange(1,2000)
            tests.append((seq(n,rng.randrange(1,500)),n))
        tests.append(([(i*7,1) for i in range(5000)],5000))
        tests.append(([(i*7+max(0,i-260)**2,1) for i in range(5000)],5000))
        for rows,n in tests:
            t=rows[-1][0]+1
            out=fn(rows,0,t,n)
            old=baseline(rows,0,t,n)
            assert all(out[k]==v for k,v in old.items())
            values=[ts for ts,k in rows for _ in range(k)]
            gaps=sorted((b-a)/1e6 for a,b in zip(values,values[1:]))
            for q in [50,90,95,99]:
                expected=gaps[(len(gaps)*q+99)//100-1] if gaps else None
                assert out[f'token_gap_p{q}_ms']==out[f'itl_p{q}_ms']==expected
            assert out['max_gap_ms']==(max(gaps) if gaps else None)
        # A count beyond float integer precision; no materialization permitted.
        huge=2**54+1
        assert fn([(1,huge),(55,1)],0,57,huge+1)['token_gap_p99_ms']==0
        assert fn([(1,10**400-1),(54,1)],0,60,10**400)["max_gap_ms"]==53/1e6
        for rows,n in [([(1,2)],3),([(1,True)],1),([(1.,4)],4),([(2,1),(1,2)],3),([(1,1)],True),([(1,0)],0)]:
            try:fn(rows,0,10,n)
            except ValueError:pass
            else:raise AssertionError('bad trace accepted')
        return dict(valid=len(tests),huge=huge,rejected=6)
    def measure(fn,p):
        stats=[]
        for rows,n in cases:
            t=rows[-1][0]+1
            start=time.perf_counter_ns()
            fn(rows,0,t,n)
            stats.append((time.perf_counter_ns()-start)/1000)
        return statistics.mean(stats),stats
    return check,measure
