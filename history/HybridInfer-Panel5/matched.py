"""Exploratory follow-up. Preserve 20 hits and test an uncompressible frontier."""
import sys, json, random, time
from pathlib import Path
from types import SimpleNamespace
from collections import OrderedDict
from statistics import median
from array import array
from calibration_stats import paired

root = Path(__file__).resolve().parent
sys.path[:0] = [str(root/'versions/r005'), str(root.parent/'HybridInfer-Panel4')]
from test_prune import store
from hybridinfer.core.routes import Routes
from hybridinfer.core.scheduler import plan_wave

paths = {k: Routes(*v) for k,v in zip(('X','Y','adaptive'),('XX','YY','XY'))}


def root_case(loc):
    def key(i):
        a = array('I',[1])*2048
        a[loc] = i
        return a.tobytes()
    keys = [key(i%5 if i<20 else 10+i)+i.to_bytes(4,'little') for i in range(96)]
    random.Random(731).shuffle(keys)
    src = OrderedDict((k,SimpleNamespace(page=i)) for i,k in enumerate(keys))
    roots = [key(i) for i in range(5)]
    expected = [k for k in src if k.startswith(tuple(roots))]
    assert len(expected) == 20
    def measure(r):
        batch = [(store(src),[memoryview(x).tobytes() for x in roots]) for _ in range(12)]
        t = time.perf_counter_ns()
        for q,rr in batch:
            result = q.invalidate(rr,route=r)
        us = (time.perf_counter_ns()-t)/12000
        assert result == expected
        assert all(q.pages.free == [src[k].page for k in expected] for q,rr in batch)
        return us
    return measure


def wave(r):
    # The second item consumes the entire remainder. No individual tail item
    # is too expensive, no price occurs more than k times.
    costs = [64,10000] + list(range(5000,8063)) + [9]*7
    t = time.perf_counter_ns()
    result = plan_wave(costs,8,10064,route=r)
    us = (time.perf_counter_ns()-t)/1000
    assert result == (0,2,*range(3065,3071))
    return us


def run():
    cases = {'last':root_case(-1),'first':root_case(0),'distinct':wave}
    data = {k:[] for k in cases}
    for i in range(-1,25):
        order = list(paths) if i%2 else list(paths)[::-1]
        aa = paths['X' if (i-1)%4 < 2 else 'Y']
        for key in (list(cases) if i%2 else list(cases)[::-1]):
            data[key].append({k:[cases[key](paths.get(k,aa)) for _ in range(3)]
                              for k in ['left',*order,'right']})
    out = {}
    for key,raw in data.items():
        obs = {k:[median(row[k]) for row in raw[2:]] for k in raw[0]}
        noise = sorted(2*abs(x-y)/(x+y) for x,y in zip(obs['left'],obs['right']))[21]
        stats = paired(obs['X'],obs['Y'],noise=noise)
        print(key,stats,noise,median(obs['adaptive']))
        out[key] = dict(raw=raw,stats=stats,aa=noise,adaptive=median(obs['adaptive']))
    (root/'report/matched.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf8',newline='\n')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    run()
