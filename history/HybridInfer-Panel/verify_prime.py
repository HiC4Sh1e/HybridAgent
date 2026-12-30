"""R5 supplemental correctness only. No performance data or new policies."""
from pathlib import Path
import sys,json,hashlib
root=Path(__file__).resolve().parent
sys.path[:0]=[str(root/'source'),str(root/'skills/ascend-bench-rsi/scripts')]
from gate import approved
from dispatch import read
import torch
from hybridinfer import Engine,EngineConfig
torch.set_num_threads(1)
torch.set_num_interop_threads(1)
d=root/'study/rounds/r005'
_,_,v,_=approved(d)
prefix=[4,7,3,2]*16384
states={}
outputs={}
def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode('utf8')).hexdigest()
for k in ['base','A','B']:
    if k!='base':
        assert v['plans'][k]['permit']=='control'
        c=int(read(d/'implementation'/k/'proposal.json')['policy']['chunk'])
        assert c==2048
    else:
        c=1024
    x=Engine(EngineConfig(prefill_chunk=c))
    try:
        assert x.prime(prefix)==65536 and x.stats()['prime_tokens']==65536
        state=x.export_state()
        states[k]=digest(state)
        outputs[k]={}
        for n in [65,257,1025,3073]:
            q=prefix+[32+i%31 for i in range(n)]
            assert x.admit([q],[0])==[65536]
            tokens=x.step()+x.decode(1023)[0]
            assert len(tokens)==1024
            outputs[k][n]=tokens
            x.reset()
            assert x.export_state()==state and x.health()
    finally:
        x.close()
assert outputs['base']==outputs['A']==outputs['B']
data=dict(phase='after seal, correctness only',prefix=len(prefix),chunks=[1024,2048,2048],
          independent_snapshot_digests=states,exact_snapshot=len(set(states.values()))==1,
          exact_outputs=True,token_digests={k:{str(n):digest(t) for n,t in o.items()} for k,o in outputs.items()})
(root/'report/prime.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf8',newline='\n')
print('3 primes, 3 x 4 x 1024 tokens match, exact snapshot =',data['exact_snapshot'])
