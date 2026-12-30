import torch
from hybridinfer import Engine, EngineConfig
import hybridinfer.core.snapshot as snap
from base64 import b64encode
from copy import deepcopy
import time,statistics
def factory(r,allowed,getmodule):
    orig=snap.unpack_page
    methods={'base':orig,**{s:getmodule(r,s)['unpack_page'] for s in allowed}}
    g=torch.Generator().manual_seed(295)
    def make(w,dtype):
        t=torch.randn((2,2,2,w,16),generator=g).to(dtype)
        return snap.pack_page(t),t
    samples=[make(w,d) for d in (torch.float32,torch.float16,torch.bfloat16) for w in (32,1024)]
    ref=Engine(EngineConfig(window=16,prefix_capacity=3),packed_decode=True)
    starts=[1,2,3,4]*1536
    ref.prime(starts)
    ref.admit([starts,starts+[8]],[1,'2'])
    state=ref.export_state()
    expected=ref.decode(1024)
    ref.close()
    def check(k):
        fn=methods[k]
        checks=0
        for text,t in samples:
            for blob in [text,text.encode('ascii')]:
                y=fn(blob,t)
                assert y.is_contiguous() and y.dtype==t.dtype and y.shape==t.shape and snap.pack_page(y)==text
                y.zero_()
                assert snap.pack_page(t)==text and snap.pack_page(fn(blob,t))==text
                checks+=1
            cases=['@'+text,text[:-3],b64encode(b'x'),b'!']
            for val in [float('nan'),float('inf'),float('-inf')]:
                item=t.clone()
                item.view(-1)[-1]=val
                cases.append(snap.pack_page(item))
            for invalid in cases:
                try:fn(invalid,t)
                except ValueError:checks+=1
                else:raise AssertionError('invalid page admitted')
        # Off-path controls. Track stricter representation checks separately from mandatory content.
        text,t=make(32,torch.float64)
        other=fn(text,t)
        assert other.dtype==t.dtype and snap.pack_page(other)==text
        checks+=1
        alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
        text,t=samples[0]
        where=-3 if text.endswith("==") else -2
        j=len(text)+where
        changed=text[:j]+alphabet[alphabet.index(text[j]) ^ 1]+text[j+1:]
        pad="accepted"
        try:
            same=fn(changed,t)
            assert snap.pack_page(same)==text
        except ValueError:pad="rejected"
        engine=Engine(EngineConfig(window=16,prefix_capacity=3))
        try:
            snap.unpack_page=fn
            engine.import_state(state)
            before=engine.export_state()
            bad=deepcopy(state)
            bad['pages'][-1]='invalid@'
            try:engine.import_state(bad)
            except ValueError:pass
            else:raise AssertionError('restore accepted damage')
            assert before==engine.export_state()
            assert expected==engine.decode(1024) and engine.health()
        finally:
            snap.unpack_page=orig
            engine.close()
        return f'{checks} cases, failed restore preserved old state, 2 x 1024 token continuations, redundant low-bit representation: {pad}'
    def run(k):
        result={}
        for value,t in samples:
            start=time.perf_counter_ns()
            for _ in range(4):methods[k](value,t)
            result[f'{t.dtype}-{t.shape[-2]}']=(time.perf_counter_ns()-start)/4000
        return statistics.mean(result.values()),result
    return check,run
