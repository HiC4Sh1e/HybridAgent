"""Outside-contract boundary. A numeric-equal float in an otherwise valid token list."""
from prepare import *
from dispatch import _write
from measure import verify
import runpy
sys.path.insert(0,str(root/'source'))
import torch
from hybridinfer import Engine,EngineConfig
torch.set_num_threads(1)
torch.set_num_interop_threads(1)
d=Path('correction/r005')
verify(d)
out={}
for side in 'AB':
    serve=runpy.run_path(str(d/'implementation'/side/'candidate.py'))['serve']
    prefix=[1,7,2,5]*16384
    engine=Engine(EngineConfig())
    engine.prime(prefix)
    requests=[prefix+[i+1]*31 for i in range(8)]
    requests[0][10]=float(requests[0][10])
    try:
        result=serve(engine,requests)
        out[side]=dict(accepted=True,hits=result[0][2])
    except ValueError as ex:
        out[side]=dict(accepted=False,error=str(ex))
    engine.close()
print(out)
_write(Path('records/types.json'),out)
