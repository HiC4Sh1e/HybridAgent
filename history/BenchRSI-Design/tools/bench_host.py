"""Trusted CPython microbenchmark. No candidate may run without a sealed permit."""
from pathlib import Path
import os,tempfile,shutil
import sys,random,statistics,time,gc,copy,platform,runpy
HOME=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HOME/'skills/ascend-bench-rsi/scripts'))
from dispatch import read,need,_write,_digest,sha
from gate import approved
from measure import begin

def workloads():
    rng=random.Random(31245)
    sizes=[48,128,512,1024,2048,4096,8192]
    for idx in range(28):
        lens=[sizes[(idx+3*i)%7] for i in range(8)]
        tables=tuple([rng.randrange(2**31) for _ in range(n)] for n in lens)
        yield tables,tuple(rng.sample(range(8),[1,2,4,8][idx%4]))

def conformance(fun,baseline,cases):
    rng=random.Random(18)
    small=tuple([0,2**31-1] if i%3 else [] for i in range(8))
    checks=cases+[(tuple([2**31-1]*8192 for _ in range(8)),tuple(range(7,-1,-1))),(small,()),(small,(0,)),(small,(0,3,6)),(small,(7,0,2,3))]
    for _ in range(64):
        checks.append((tuple([rng.randrange(2**31) for _ in range(rng.randint(0,30))] for _ in range(8)),
                    tuple(rng.sample(range(8),rng.randint(0,8)))))
    for tables,slots in checks:
        src=copy.deepcopy(tables)
        x=fun(src,slots)
        ref=baseline(tables,slots)
        need(type(x)==tuple and type(x[0])==tuple and type(x[1])==bytes and x==ref and src==tables,'invalid materialization')
        for table in src:
            if table:table[0]^=99
            else:table.append(27)
        need(x==ref and fun(src,slots)==baseline(src,slots),'stale or borrowed table')
    return len(checks)*2

def timed(fn,cases,iters):
    begin_ns=time.perf_counter_ns()
    for _ in range(iters):
        for rows,ids in cases:fn(rows,ids)
    return (time.perf_counter_ns()-begin_ns)/1000/(len(cases)*iters)

def main(r):
    f,b,v,auth=approved(r)
    need(all(x['permit']!='none' for x in auth['contracts'].values()),'paired validation not permitted')
    need(sys.version_info[:2]==(3,10) and sys.byteorder=='little','wrong platform')
    from array import array
    need(array('I').itemsize==4,'bad ABI')
    cases=list(workloads())
    permit=begin(r)
    reference=runpy.run_path(str(r/'public/baseline.py'))['pack']
    fn={}
    for s in 'AB':
        shutil.copyfile(r/'implementation'/s/'candidate.py',s+'.py')
        fn[s]=runpy.run_path(s+'.py')['pack']
    checks={s:conformance(fn[s],reference,cases) for s in fn}
    for method in (reference,*fn.values()):timed(method,cases,3)
    reps=16
    rows=[]
    order=[]
    digest=_digest(cases)
    gc.disable()
    try:
        for i in range(reps):
            sequence=('AB','BA')[i%2]
            first=timed(reference,cases,1)
            aa=[timed(fn['A'],cases,6) for _ in range(2)]
            values={s:timed(fn[s],cases,6) for s in sequence}
            last=timed(reference,cases,1)
            rows.append(dict(id=str(i+1),workload=digest,aa=aa,**values))
            order.append(dict(order=sequence,baseline=[first,last]))
    finally:gc.enable()
    need(digest==_digest(cases),'workload modified')
    _write(r/'evidence/timings.json',dict(rows=rows,details=order,checks=checks,runner=sha(Path(__file__)),
                clock='perf_counter_ns',python=platform.python_version(),machine=platform.machine(),cases=len(cases)))
    _write(r/'evidence/measurement.json',dict(scope='cpu',contract_hash=permit['contract_hash'],artifact='timings.json',
           outcomes={s:dict(status='ok',reason=f'{checks[s]} correctness and post-write checks passed') for s in fn},rows=rows))
if __name__=='__main__':
    need(sys.argv[1:]==['--trusted-local-code'],'audit candidate modules before running')
    cwd=os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        try:
            os.chdir(tmp)
            main(HOME/'rounds/host')
        finally:os.chdir(cwd)
