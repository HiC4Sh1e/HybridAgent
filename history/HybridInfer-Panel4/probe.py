"""Post-label diagnostics for shared prompt admission. No fitting on the timed forecasts."""
from campaign import root, _write, path, gate
import statistics as st
import timeit
import torch
from operator import is_
from itertools import repeat
from hybridinfer import EngineConfig
from hybridinfer.core.cache import encode_ids

def probe():
    gate.approved(path(2))
    cfg = EngineConfig()
    samples = {}
    costs = []
    for n, shared, repeat_n in [(64, False, 512), (1024, True, 64), (4096, False, 16), (16384, False, 6)]:
        a = [23] * n
        if shared:
            a = tuple(a)
        tests = {
            'map_type': 'all(map(is_,map(type,a),repeat(int)))',
            'encoder': 'encode_ids(a,cfg)',
            'joint': 'all(map(is_,map(type,a),repeat(int))) and encode_ids(a,cfg)',
        }
        samples[n] = d = {}
        for k, stmt in tests.items():
            trials=timeit.repeat(stmt, globals={**globals(),'a':a,'cfg':cfg}, repeat=17, number=repeat_n)
            d[k]=[t*1e6/repeat_n for t in trials[2:]]
        s={k:st.median(v) for k,v in d.items()}
        costs.append(s['joint'])
        print(n,{k:round(v*1000/n,2) for k,v in s.items()})
    term=sum(i*t*u/10 for i,(t,u) in enumerate(zip(costs,[1,1,8,1]),1))
    print('joint weighted us',term,'prior',.029*16595.2)
    _write(root/'report/probe.json',dict(raw_us=samples,weighted_us=term,prior_us=.029*16595.2))

if __name__=='__main__':
    torch.set_num_threads(1)
    probe()
