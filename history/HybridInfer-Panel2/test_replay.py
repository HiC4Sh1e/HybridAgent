"""Verify idempotent streaming metrics against an independent order-statistics reference."""
import random,time,math
from hybridinfer.core.timing import delivery_stats
API='Meter'
def expected(rows):
    cnt=sum(r[1] for r in rows)
    if cnt<2:return cnt,None,None,None,None
    nonzero=sorted(v[0]-u[0] for u,v in zip(rows,rows[1:]) if v[0]!=u[0])
    zero=cnt-1-len(nonzero)
    def get(q):
        i=((cnt-1)*q+99)//100
        return 0 if i<=zero else nonzero[i-zero-1]
    return cnt,get(50),get(90),get(99),get(100)
def make():
    rng=random.Random(409)
    def data(n):
        t=0
        out=[]
        for i in range(n):
            t+=rng.choice([0,3,7,200,1000000,18,rng.randrange(2,6000000)])
            k=rng.randrange(1,9) if i%367 else 1536
            out.append((t,k))
        return out
    workload=data(8192)
    actions=[]
    gold=[]
    for i,(t,k) in enumerate(workload):
        actions.append((i,t,k))
        if i%20==0:
            j=rng.randrange(i+1);actions.append((j,*workload[j]))
        if i%64==63:
            actions.append(None)
            gold.append(expected(workload[:i+1]))
    actions.append(None);gold.append(gold[-1])
    def check(M):
        attempts=0
        for rows in [[(0,99),(70,1),(70,1)],[(0,1),(0,2),(1,2)],[(0,99),(1,1),(100000,1),(100000,1)],[(2**58,2**22),(2**58+2,1)],[(i*2,1) for i in range(520)]+[(10**9,1),(2*10**9,1)],data(256)]:
            meter=M()
            assert meter.report()==(0,None,None,None,None)
            for i,(t,k) in enumerate(rows):
                assert meter.add(i,t,k) is True
                assert meter.add(0,*rows[0]) is False
                want=expected(rows[:i+1])
                assert meter.report()==want and meter.report()==want
                assert all(x is None or type(x)==int for x in meter.report())
                for event in [(i,t,k+1),(i+2,t,k),(i+1,t,True),(i+1,t,0),(i+1,t-1,k),(False,t,k),(i+1,False,k)]:
                    try:meter.add(*event)
                    except ValueError:pass
                    else:raise AssertionError('invalid accepted '+repr(event))
                    attempts+=1
                    assert meter.report()==want,'mutated after failure'
            if want[0]<100000:
                baseline=delivery_stats(rows,0,t,want[0])
                assert baseline['token_gap_p99_ms']==want[3]/1e6
        return dict(invalid=attempts,legacy_p99=True,final_tokens=gold[-1][0])
    def run(M,p):
        start=time.perf_counter_ns()
        m=M();reports=[]
        for action in actions:
            if action is None:reports.append(m.report())
            else:m.add(*action)
        ms=(time.perf_counter_ns()-start)/1e6
        assert reports==gold
        return ms,dict(queries=len(reports),final=reports[-1])
    return check,run
