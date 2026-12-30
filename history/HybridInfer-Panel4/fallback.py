"""Post hoc falsifier suggested in J3's decision. Does not change the official label."""
import runpy,time,tracemalloc,random
from statistics import median
from campaign import path, gate, _write, root
from test_plan import make

def main():
    d=path(5)
    _,_,v,_=gate.approved(d)
    assert all(v['plans'][k]['permit']!='none' for k in 'AB')
    fun={k:runpy.run_path(str(d/'implementation'/k/'candidate.py'))['plan_wave'] for k in 'AB'}
    xs=[([1,5]+[2]*(n-2),8,6) for n in [32,256,2048,4096]]
    for op in fun.values():
        for args in xs:assert op(*args)==(0,2,3)
    def time_one(op,x):
        t=time.perf_counter_ns()
        op(*x)
        return (time.perf_counter_ns()-t)/1000
    out=[]
    rng=random.Random(454)
    for x in xs:
        raw=[]
        for p in range(-1,25):
            row={}
            for k in ('AB' if p%2 else 'BA'):
                row[k]=[time_one(fun[k],x) for _ in range(3)]
            raw.append(row)
        peak={}
        for k in 'AB':
            tracemalloc.start()
            fun[k](*x)
            peak[k]=tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
        values=[[median(t[k]) for t in raw[2:]] for k in 'AB']
        ds=[100*(1-a/b) for a,b in zip(*values)]
        draws=sorted(median(rng.choices(ds,k=24)) for _ in range(3000))
        record=dict(n=len(x[0]),med_us=list(map(median,values)),peak_bytes=peak,
                    relative_to_B=[median(ds),draws[74],draws[2924]])
        print(record)
        out.append(dict(**record,raw_us=raw))
    _write(root/'report/fallback.json',out)

if __name__=='__main__':main()
