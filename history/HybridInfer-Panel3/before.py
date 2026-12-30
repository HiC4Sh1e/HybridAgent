from pathlib import Path
import sys,json,torch
sys.path.insert(0,'source')
from hybridinfer import Engine,EngineConfig,ContinuousBatcher
torch.set_num_threads(1)
e=Engine(EngineConfig(prefill_chunk=4,max_batch_size=3))
q=ContinuousBatcher(e,chunked_prefill=True)
q.submit(1,[1,2,3,4,5],max_new_tokens=1024)
assert not q.tick() and q._partial is not None
results={'bool_cancel':q.cancel(True),'partial_lost':q._partial is None}
e.close()
e=Engine(EngineConfig(prefill_chunk=4,max_batch_size=3))
e.prime([9])
q=ContinuousBatcher(e,chunked_prefill=True)
q.submit(0,[1,2,3,4],max_new_tokens=1024)
q.submit(1,[9],max_new_tokens=1024)
results['first_tick']=[z.request_id for z in q.tick()]
v=q.export_state()
v['engine']['version']=True
v['version']=2.0
v['prefill_chunk']=4.0
try:q.import_state(v)
except ValueError:results['wrong_version_accepted']=False
else:results['wrong_version_accepted']=True
e.close()
from hybridinfer.core.timing import delivery_stats
results['incorrect_count_accepted']=delivery_stats([(1,1),(5,1023)],0,7,1050)['tpot_ms']
print(results)
Path('records/original.json').write_text(json.dumps(results,indent=2),encoding='utf8')
