"""Target host-path negative controls. python -B probe_host.py PATH_TO_HYBRIDINFER"""
import sys, json
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace as NS
root=Path(sys.argv[1]).resolve()
sys.path[:0]=[str(root),str(root/'tests')]
import numpy as np
from test_ds41 import TestPrefix,PrefixKV
worker=TestPrefix()._chunk_worker
result={}
def packet_case(mode):
    w=worker(2)
    calls=[]; queued=[]; control=[]
    w.engine.reducer.check=lambda: control.append("checked")
    def read(i):
        queued.remove(i)
        p=np.zeros((2,10),dtype=np.int64)
        for j in range(2):
            p[j].view("<i4")[:3]=[w.starts[j][0]+(i+1)*6+(mode=='cursor'),6,5]
            p[j,4:]=[16,17,18,19,20,21]
        if mode=='payload':
            p[:,4]=[-1,128]
        return p
    def hook(t,i,data):
        if t=='packet':
            calls.append(i)
            if mode=='write': data[:,4]=42
            if mode=='raise': raise RuntimeError('observer failed')
    graph=NS(enqueue=queued.append,read=read)
    w.graphs[(2,'tp8')]=graph
    tokens=None;err=None
    try:
        tokens=w.infer(dict(token_ids=[[1,2],[3,4]],max_new_tokens=8,plan='tp8'),observer=hook)['token_ids']
    except RuntimeError as exc:
        err=str(exc)
    return dict(tokens=tokens,observer=calls,queued=queued,health=w.health(),reducer=control,error=err)
for m in ['ok','payload','write','raise','cursor']:result[m]=packet_case(m)
assert result['ok']['tokens'][0][1]==16 and result['write']['tokens'][0][1]==42
assert [row[1] for row in result['payload']['tokens']]==[-1,128]
for m in ('raise','cursor'):
    assert result[m]['error'] and result[m]['health'] and result[m]['queued']==[1] and not result[m]['reducer']
def install(bank, path, ids):
    if path=='missing': raise FileNotFoundError('ready')
    bank.extend(ids)
def installed():
    w=worker(4)
    ps=[[j+1]*128 for j in range(4)]
    with patch.object(PrefixKV,'load',install):
        handles=w.load_prefixes([(None,p) for p in ps])
    return w,ps,handles
w,ps,handles=installed()
with patch.object(w.engine,'_prefill_tokens',wraps=w.engine._prefill_tokens) as run:
    try:w.infer(dict(token_ids=[[9,9]]*4,plan='absent',max_new_tokens=1))
    except ValueError as exc:
        result['bad_plan']=dict(error=str(exc),prefills=run.call_count,handles_before=len(handles),handles_after=len(w._prefix_ids))
assert result['bad_plan']['handles_after']==0 and result['bad_plan']['prefills']==4
for miss in (False,True):
    w,ps,h=installed()
    prompts=[p+[7,8] for p in ps]
    if miss: prompts[-1][0]=11
    result['miss_'+str(miss)]=w.prepare(prompts)
assert result['miss_False']==[128]*4 and result['miss_True']==[0]*4
w=worker(2)
def tagged(bank,path,ids):
    install(bank,path,ids)
    bank.anchor.fill_(112)
with patch.object(PrefixKV,'load',tagged):
    try:w.load_prefixes([(None,[5,6]),('missing',[7,8])])
    except FileNotFoundError:pass
    else:raise AssertionError('expected failure')
    result['partial']=dict(health=w.health(),handles=len(w._prefix_ids),retry=w.infer(dict(token_ids=[[5,6],[5,6]],max_new_tokens=1)))
assert result['partial']['retry']['token_ids']==[[112],[112]]
print(json.dumps(result,indent=2))
