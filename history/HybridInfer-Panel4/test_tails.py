import random,time

API='batch_gaps'
def make():
    def case(m,n,k,low):
        rng=random.Random(582)
        rows=[]
        for _ in range(m):
            t=0;row=[(0,k)]
            for i in range(1,n):
                if i%5:t+=rng.randint(1,8 if low else 1000000)
                row.append((t,k))
            rows.append(row)
        return rows
    cases=[case(*x) for x in [(1,256,1,0),(8,512,1,1),(8,2048,4,0),(8,4096,128,0)]]
    def check(fn):
        rng=random.Random(450)
        from copy import deepcopy
        tests=[*deepcopy(cases),[[(0,1)]],[[(1,2**500)]],[[(0,1),(2**59,2)],[(51,2),(51,3)]]]
        for n in (9,10,11,98,99,100,101,199,200,201,2**54,10**400):
            tests.append([[(0,n),(0,1),(123,1)],[(999,1)]])
        for _ in range(200):
            rows=[]
            for i in range(rng.randint(1,8)):
                t=rng.randint(100,500)
                row=[]
                for _ in range(rng.randint(1,80)):
                    t+=rng.choice([0,1,7,rng.randint(1,10000)])
                    row.append((t,rng.randint(1,30)))
                rows.append(row)
            tests.append(rows)
        for rows in tests:
            m=sum(n for row in rows for t,n in row)-len(rows)
            gaps=sorted(b[0]-a[0] for row in rows for a,b in zip(row,row[1:]))
            zero=m-len(gaps)
            def q(p):
                if not m:return None
                rank=(p*m+99)//100
                return 0 if rank<=zero else gaps[rank-zero-1]
            ref=tuple(q(p) for p in (50,90,99,100))
            actual=fn(rows)
            assert type(actual) is tuple and actual==ref and all(x is None or type(x) is int for x in actual)
        class Num(int):pass
        bad=[[],[[]], [[(4,1),(2,1)]], [(1,1)], [[(0,1),[1,1]]], [[(0,1)],[]]]
        for pair in [(True,1),(1,False),(1,0),(2**60,1),(-1,1),(0,Num(2)),(1,),('3',1)]:
            bad.append([[(0,1),pair]])
        for x in bad:
            try:fn(x)
            except ValueError:pass
            else:raise AssertionError(f'accepted {x}')
        assert fn([[(0,2),(1,1)]])==(0,1,1,1)
        return dict(valid=len(tests),rejected=len(bad),retry=True)
    def measure(fn,p):
        stats=[]
        for x,n in zip(cases,[8,2,1,1]):
            t=time.perf_counter_ns()
            for _ in range(n):fn(x)
            stats.append((time.perf_counter_ns()-t)/(1000*n))
        return sum(i*x/10 for i,x in enumerate(stats,1)),stats
    return check,measure
