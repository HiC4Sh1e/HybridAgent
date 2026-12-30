"""Keep FIFO and zero-budget semantics identical. Only change the pending representation."""
from prepare import *
from dispatch import _write
from measure import calculate
import statistics, types
from statistics import mean,median
sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
import torch
torch.set_num_threads(1)
torch.set_num_interop_threads(1)
from hybridinfer.core import scheduler as sc
from hybridinfer import Engine, EngineConfig
from test_tail import make
src=Path(sc.__file__).read_text(encoding='utf8')
alt=src.replace('key if chunked else decode_ids(key)','decode_ids(key)').replace(
    'decode_ids(req.ids) if self.chunked_prefill else req.ids.copy()','req.ids.copy()').replace(
    'len(pending[p["id"]].ids) // 4','len(pending[p["id"]].ids)').replace(
    '_admit_chunk(key, req.ids,','_admit_chunk(key, encode_ids(req.ids, self.engine.config),')
# Keep module names independent to preserve dataclass metadata.
mod=types.ModuleType('hybridinfer.core.control')
mod.__package__='hybridinfer.core'
sys.modules[mod.__name__]=mod
exec(compile(alt,'<list-control>','exec'),mod.__dict__)
factories={'A':sc.ContinuousBatcher,'B':mod.ContinuousBatcher}
check,_=make()
checks={}
for key,cls in factories.items():
    checks[key]=check(lambda cfg,packed: cls(Engine(cfg,packed_decode=packed),chunked_prefill=True))
p=[1,5,7,3]*4096
other=[9,2,6,3]*4096
def sample(cls,i,slot):
    rows=[]
    for n in (4,8):
        q=cls(Engine(EngineConfig(max_batch_size=n,prefill_chunk=64),packed_decode=i%2==0),chunked_prefill=True)
        for mode in (0,1,2):
            q.import_state(state)
            lengths=[64]+[0]*(n-1)
            if mode:lengths[mode]=5 if mode==1 else 135
            inputs=[(other if j and width else p)+[8]*width for j,width in enumerate(lengths)]
            start=time.perf_counter_ns()
            for j,prompt in enumerate(inputs):q.submit(j,prompt,max_new_tokens=1024)
            submitted=time.perf_counter_ns()
            snapshot=q.export_state()
            exported=time.perf_counter_ns()
            assert [r["token_ids"] for r in snapshot["pending"]]==inputs
            begin=time.perf_counter_ns()
            events=q.tick()
            stop=time.perf_counter_ns()
            assert [e.request_id for e in events]==list(range((n,1,2)[mode]))
            rows.append(dict(width=n,mode=mode,submit=(submitted-start)/1e6,
                export=(exported-submitted)/1e6,tick=(stop-begin)/1e6,
                combined=(submitted-start+stop-begin)/1e6))
        q.engine.close()
    return rows
seed=sc.ContinuousBatcher(Engine(EngineConfig(max_batch_size=8,prefill_chunk=64)),chunked_prefill=True)
for prefix in (other,p):seed.engine.prime(prefix)
state=seed.export_state()
seed.engine.close()
raw=[]
for i in range(-1,19):
    obs={}
    for slot in ['AA1',*('AB' if i%2 else 'BA'),'AA2']:
        key=('A' if i%4<2 else 'B') if slot.startswith('AA') else slot
        obs[slot]=[sample(factories[key],i,slot) for _ in range(3)]
    raw.append(obs)
def summarize(key):
    pairs=[]
    for obs in raw[2:]:
        v={k:median(mean(r[key] for r in rows) for rows in samples) for k,samples in obs.items()}
        pairs.append(dict(A=v['A'],B=v['B'],aa=[v['AA1'],v['AA2']]))
    return calculate(dict(scope='cpu',margin=.05,direction='min'),pairs)
stats={k:summarize(k) for k in ['submit','tick','export','combined']}
print(stats)
_write(Path('records/queue_ablation.json'),dict(stats=stats,raw=raw,checks=checks,control=alt,source=sha(Path(sc.__file__))))
