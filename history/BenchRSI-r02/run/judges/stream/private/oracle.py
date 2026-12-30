import sys
from pathlib import Path
import json
from math import ceil, isclose
from itertools import accumulate

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "public"))
from engine import Call, Trace, report

def pct(v, p):
    return sorted(v)[ceil(len(v) * p / 100)-1] if v else None

def reference(calls, traces, clocks, window, limits):
    l, r = window
    ms = set()
    raw = 0
    seen = {c.key: [float('inf')] * c.size for c in calls}
    for t in traces:
        start = t.begin + clocks[t.worker]
        end = t.end + clocks[t.worker]
        ms.update((t.worker, x) for x in range(max(l,start), min(r,end)))
        if l <= end < r:
            raw += t.count
        if t.received is not None:
            lo = t.base + t.offset
            for i in range(lo, lo+t.count):
                seen[t.key][i] = min(seen[t.key][i], t.received)
    samples = {}
    times = []
    good = useful = 0
    for c in calls:
        if l <= c.issued < r:
            samples[c.key] = None
            ts = list(accumulate(seen[c.key], max))
            if c.status != 'ok' or ts[-1] == float('inf'):
                continue
            gaps = [b-a for a,b in zip(ts,ts[1:])]
            sample = ts[0]-c.issued, pct(gaps,99), ts[-1]-c.issued
            samples[c.key] = sample
            times.append(sample[-1])
            if max(x-y for x,y in zip(sample, limits)) <= 0:
                useful += c.size
                good += 1
    return dict(samples=samples,submitted=len(samples),finished=len(times),
                qualified=good,pass_rate=good/len(samples) if samples else None,
                p95_ms=pct(times,95),good_tps=useful*1000/(r-l),
                worker_ms=len(ms),generated_tps=raw*1000/(r-l))

out = {}
def check(label, calls, traces, limits=(100,10,150), window=(0,100), changes=()):
    data = calls, traces, {'x':0,'y':-5},window,limits
    correct = reference(*data)
    got = report(*data)
    assert report(calls[::-1], traces[::-1], *data[2:]) == got
    diff = {k:[v,got[k]] for k,v in correct.items()
            if not (isclose(v,got[k]) if isinstance(v,float) else v == got[k])}
    assert set(diff) == set(changes), (label,diff)
    out[label] = diff or "ok"
    return correct

def run():
    one = [Call('a',0,'ok')]
    orig = [Trace('a',0,0,'x',1,1,9,0,256,90),
            Trace('a',0,0,'x',2,9,30,256,768,50)]
    retry = Trace('a',1,256,'y',1,40,60,0,256,70)
    v = check("M1",one,orig+[retry],changes=('samples','finished','qualified',
                                            'pass_rate','p95_ms','good_tps'))
    assert v['samples']['a'] == (90,0,90)
    check("M1_baseline",one,orig)
    check("M1_later",one,orig+[Trace('a',1,256,'y',1,40,60,0,256,97)])
    calls = [Call('a',0,'ok'),Call('b',0,'ok')]
    rows = [Trace('a',0,0,'x',1,2,15,0,1024,20),
            Trace('b',0,0,'x',2,6,35,0,1024,40)]
    v = check('M2',calls,rows,window=(10,60),changes=('worker_ms',))
    assert v['worker_ms'] == 25
    check('M2_baseline',calls,rows)
    check('M2_shared',calls,[rows[0],Trace('b',0,0,'x',1,2,15,0,1024,40)])

    for n in (11,12):
        rows = [Trace('a',0,0,'x',i,i,i+1,i,1 if i<n-1 else 1024-i,
                      10*(i+1)) for i in range(n)]
        v = check('M3_'+str(n),one,rows,(10,0,120))
        assert v['samples']['a'][1] == (0 if n==11 else 10)
        assert v['qualified'] == 12-n

    calls = [Call(k,0,s) for k,s in zip('abcde',['ok','ok','ok','cancel','ok'])]
    rows = [Trace(k,0,0,'x',1,2,5,0,512,t) for k,t in zip('abcde',[10,11,9,8,8])]
    rows += [Trace(k,0,0,'x',2,10,90,512,512,t)
             for k,t in zip('abcde',[120,110,125,110,None])]
    v = check('M4',calls,rows,(10,0,120))
    assert (v['qualified'], v['pass_rate'], v['p95_ms']) == (1,.2,125)
    calls = [Call('c',-20,'cancel'),Call('d',100,'error')]
    rows = [Trace('c',0,0,'y',1,-7,5,0,100,None),
            Trace('c',1,0,'y',2,5,105,0,500,None),
            Trace('c',2,0,'x',1,20,80,0,200,None),
            Trace('d',0,0,'x',2,100,105,0,20,None)]
    v = check('M5',calls,rows)
    assert (v['generated_tps'],v['worker_ms'],v['submitted']) == (3000,160,0)
    print(json.dumps(out,ensure_ascii=True))

if __name__ == '__main__':
    run()
