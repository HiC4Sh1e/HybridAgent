"""Post-seal diagnostic. Rotate weights with and without the required invalidation."""
from prepare import *
from dispatch import _write
from measure import verify
import runpy
sys.path.insert(0,str(root/'source'))
import torch
from hybridinfer import Engine,EngineConfig,ContinuousBatcher
torch.set_num_threads(1)
torch.set_num_interop_threads(1)
r=Path('study/rounds/r003')
verify(r)
tests=[]
for side in 'AB':
    C=runpy.run_path(str(r/'implementation'/side/'candidate.py'))['Switch']
    for notify in [False,True]:
        x=Engine(EngineConfig(max_batch_size=4,prefill_chunk=64))
        q=ContinuousBatcher(x,chunked_prefill=True)
        x.prime([1,5,3,7]*1536)
        q.submit('x',[1,5,3,7]*1536,max_new_tokens=1024)
        q.tick()
        state=q.export_state()
        w=C(q,0)
        assert w.install(1,state)
        if notify and hasattr(w,'invalidate_model_tag'):w.invalidate_model_tag()
        with torch.no_grad():x.model.embedding[1,0].add_(0.25)
        assert w.current.export_state()['engine']['model']!=state['engine']['model']
        accepted=w.install(2,state)
        tests.append(dict(side=side,invalidation_requested=notify,accepted_old_state=accepted,generation=w.generation))
        x.close()
print(tests)
_write(Path('records/rotation.json'),tests)
