import itertools,time,random
API='plan_wave'
def make():
    rng=random.Random(404)
    def draw(n):return [64]+rng.choices([0,4,16,32,65,256],k=n-1)
    cases=[(draw(32),4,64),(draw(256),8,64),([64]+[65]*2040+[0]*7,8,64),(draw(4096),8,256)]
    def brute(c,s,b):
        if not c or c[0]>b:return ()
        for k in reversed(range(min(len(c),s))):
            for tail in itertools.combinations(range(1,len(c)),k):
                if c[0]+sum(c[i] for i in tail)<=b:return (0,*tail)
    def check(fn):
        rng=random.Random(100)
        xs=[([],1,0),([64,0,0],8,64),([65,0,0],8,64),([1,5,2,2,0],3,6),([1,4,2,2,1,1],4,7),([0]*25,8,0),([10**400,0,0],3,10**400)]
        for i in range(2000):
            xs.append((rng.choices([0,0,1,2,4,8,9,10],k=rng.randrange(14)),rng.randint(1,8),rng.randrange(24)))
        for c,s,b in xs:
            arg=c.copy();val=fn(arg,s,b);assert arg==c
            assert type(val) is tuple and val==brute(c,s,b),(c,s,b,val)
        for c,s,b in cases:
            state=c.copy()
            val=fn(c,s,b)
            assert c==state and len(val)==s and val[0]==0
            assert len(set(val))==s and sum(c[i] for i in val)<=b
            assert val==tuple(sorted(val)) and 0<=val[0]<=val[-1]<len(c)
            start=1;left=b-c[0]
            for i,idx in enumerate(val[1:],2):
                for j in range(start,idx):
                    tail=sorted(c[j+1:])[:s-i] if c[j]<=left else []
                    assert c[j]>left or c[j]+sum(tail)>left
                start=idx+1;left-=c[idx]
        class Num(int):pass
        bad=[((),1,0),([0]*10+[True],2,0),([1,Num(1)],1,0),([0.,1],1,2),([1,-1],2,0),([],True,1),([],9,0),([],0,1),([],1,-1),([],1,True)]
        for x in bad:
            try:fn(*x)
            except ValueError:pass
            else:raise AssertionError('bad costs')
        assert fn([1,0,1],2,1)==(0,1)
        return dict(exhaustive_oracle=len(xs),rejected=len(bad),retry=True)
    def measure(fn,p):
        stats=[]
        for x,n in zip(cases,[24,10,3,2]):
            t=time.perf_counter_ns()
            for _ in range(n):fn(*x)
            stats.append((time.perf_counter_ns()-t)/(1000*n))
        return sum(i*x/10 for i,x in enumerate(stats,1)),stats
    return check,measure
