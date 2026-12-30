"""R4 secondary frequency sweep on the same packet trace, not a new trial."""
from prepare import *
from dispatch import _write
from measure import verify
import runpy,statistics as st,random,gc
from time import perf_counter_ns
r=study/'rounds/r004'
verify(r)
classes={k:runpy.run_path(str(r/'implementation'/k/'candidate.py'))['Meter'] for k in 'AB'}
rng=random.Random(409)
rows=[]
t=0
for i in range(8192):
    t+=rng.choice([0,3,7,200,1000000,18,rng.randrange(2,6000000)])
    k=rng.randrange(1,9) if i%367 else 1536
    rows.append((t,k))
timeline=[]
for i,(t,k) in enumerate(rows):
    timeline.append((i,t,k))
    if i%20==0:
        j=rng.randrange(i+1)
        timeline.append((j,*rows[j]))
    timeline.append(i+1)
def run(cls,events):
    start=perf_counter_ns()
    m=cls();out=[]
    for x in events:
        if x is None:out.append(m.report())
        else:m.add(*x)
    ms=(perf_counter_ns()-start)/1e6
    return ms,out
gc.disable()
data={}
for q in [16,64,256,1024]:
    events=[None if type(x)==int else x for x in timeline if type(x)!=int or x%q==0]+[None]
    samples=[]
    for i in range(14):
        t={k:run(classes[k],events) for k in ('AB' if i%2 else 'BA')}
        assert t['A'][1]==t['B'][1] and t['A'][1][-1][0]==72367
        samples.append({k:t[k][0] for k in 'AB'})
    data[str(q)]=dict(warm=samples[:2],formal=samples[2:],medians={k:st.median(z[k] for z in samples[2:]) for k in 'AB'})
    print(q,data[str(q)]['medians'])
_write(Path('records/frequency.json'),data)
