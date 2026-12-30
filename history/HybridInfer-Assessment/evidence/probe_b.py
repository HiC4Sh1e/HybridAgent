"""Reproduce B probes. Only local DS41 host logic, CPU stand-ins and archived data."""
from pathlib import Path
import sys, json, gzip, statistics
from types import SimpleNamespace as NS
from unittest.mock import patch
from collections import Counter
import numpy as np
import torch
ROOT = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[2] / "work/stock-1k-26/HybridInfer"
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from test_ds41 import TestPrefix
from test_ds41_pages import Memory
from hybridinfer.backends.ascend950.ds41 import BASE, PrefixKV, digest
from hybridinfer.backends.ascend950.ds41_pages import Field, Layout, PagePool
from hybridinfer.backends.ascend950.ds41_runtime import DeepSeekBatch
print("CPU", sys.version.split()[0], torch.__version__, np.__version__)

def layout(page_mib):
    fields = []
    size = 0
    for r in (2, 2, 2, 1):
        for row in (1024, 256):
            f = Field(size, row, r)
            size = f.end(1 << 20)
            fields.append(f)
    return Layout(1 << 20, size, page_mib << 20, tuple(fields))

for m in (2,4,8,16):
    l = layout(m)
    n = BASE+524288
    hot = BASE+524160
    total = len(l.regions(l.target(n))[0])
    shared = len(l.prefix(hot, True, False)[0])
    print('B05/B07 pageMiB, poolMiB, cold8MiB, hot8MiB, budgetNoShareMiB',
          m,l.budget(8,.95)*m,8*total*m,(8*total-7*shared)*m,l.budget(8,0)*m)
for length in (6144,65536,524288):
    payload = sum(f.end(BASE+length)-f.start for f in l.fields)
    print('B07/B10 length, payloadMiB, rank8MiB, ms@10GiBs/rank, 25GiBs/rank', length, payload/2**20, payload*8/2**20, payload/2**30*100, payload/2**30*40)
with gzip.open(ROOT / "benchmarks/ds41-pool.jsonl.gz") as f:
    rows = list(map(json.loads,f))
for i in [213,214,422,423]:
    r = rows[i-1]
    assert r['tokens']==32768 and r['batch']==8 and r['output']==rows[212]['output']
    print('B06',i,r['kind'],r['window'],'TTFT',round(statistics.mean(r['first'])-r['begin'],4),
          'p50,p95,p99,max',np.round(r['packet_ms'],4),'maps',[(t[0],t[2]) for t in r['changes']],
          'free',r['after']['free_pages'],'rounds',r['n_packets'])
for i,r in enumerate(rows,1):
    if r['event']=='pool_install' and r['kind']=='pool':
        print('B07 install line,case,ms,physical',i,r['case'],round(r['end']-r['begin'],4),r['kv']['physical_pages'])

for lens in [(1,257),(257,1),(1,1)]:
    for b in (128,256,4096):
        w = TestPrefix()._chunk_worker(2,b)
        w._clear_prefixes()
        ticks=[]
        def obs(k,j,v):
            ticks.append((k,j,v))
        with patch.object(w.engine,'_prefill_tokens',wraps=w.engine._prefill_tokens) as fc:
            w.infer(dict(token_ids=[[t]*n for t,n in zip((3,4),lens)], max_new_tokens=1),observer=obs)
            print('B01/B02',lens,b,'begin/ready/first',' '.join(k+str(j) for k,j,v in ticks if k!='chunk'),
                  'pos+len',[(c.kwargs['start_pos'],c.args[0].size(1)) for c in fc.call_args_list])
w=TestPrefix()._chunk_worker(1)
w.pin([1]*128)
for idx in [128,127,126]:
    w.pin([1]*128)
    ids = [1]*129
    ids[idx] = 2
    print('B04/B12 diff at', idx, 'hit,work',[(ev.cache_hits,ev.chunk_tokens) for ev in w.prepare_chunks([ids])])

for boundary in [16384, 16896]:
    for order in [(0,1),(1,0)]:
        vm=Memory()
        pool=PagePool(Layout(32768,98304,2048,(Field(0,2,2),Field(32768,2,1))),vm)
        a,b,c=[pool.new(boundary) for _ in range(3)]
        b.share_from(a,boundary)
        c.share_from(a,boundary)
        original=c.pages.copy()
        a.writable(boundary-2048,boundary)
        for j in order:
            (a,b)[j].discard()
        assert c.pages==original and set(pool.refs.values())=={1}
        print('B08 boundary,order,surviving pages',boundary,order,pool.stats()['physical_pages'])
        pool.close()
        assert not vm.live
vm=Memory()
pool=PagePool(Layout(32768,98304,2048,(Field(0,2,2),Field(32768,2,1))),vm)
a,b=[pool.new(16384) for _ in range(2)]
b.share_from(a,16384)
with patch.object(vm,'map',side_effect=RuntimeError('injected map failure')):
    try:
        b.writable(1024,2048)
    except RuntimeError as ex:
        print("B08",ex)
b.ensure(16384)
print("B08 after ensure limit, missing, refs-valid",b.limit,sorted(pool.layout.regions(b.limit)[0]-b.pages.keys()),pool.stats()['mapped_pages'])
try:
    b.writable(1024,2048)
except KeyError as ex:
    print("B08 retry KeyError",ex)
pool.close()

def driver(widths, budget, n, rate, eos=(), bad=False):
    # Full-size page accounting. No actual backing arrays for the KV bank.
    batch=len(widths)
    vm=Memory()
    vm.tensor=lambda addr,size: torch.zeros(1)
    pool=PagePool(layout(16),vm)
    pool.preallocate(8,rate)
    w=TestPrefix()._chunk_worker(batch,4096)
    w._clear_prefixes()
    def make_lane(lane):
        lane.model.layers=[]
        lane.journal.cap=1<<20
        lane.stop_pos=(1<<20)-8
        lane.journal.paged=pool.new(BASE)
        lane.journal.bank=lane.journal.paged.bank
        def forward(x, start_pos):
            lane.model.position=lane.model.hash.position=lane.draft.position=start_pos+x.size(1)
            return torch.tensor([[2]])
        lane._prefill_tokens=forward
    for lane in w.lanes:
        make_lane(lane)
    w.unpin()
    ticks=Counter()
    def observe(k,j,v):
        ticks[k]+=1
        if k=='first':
            ticks['free_first']=len(pool.free)
    def packet(step):
        pk=np.zeros((batch,10),dtype='<i8')
        for j,d in enumerate(widths):
            pk[j].view('<i4')[:3]=[BASE+n+(step+1)*d,d,d-1]
            pk[j,4:4+d]=7
            if (j,step) in eos: pk[j,4]=127
        if bad: pk[0].view('<i4')[1]=0
        return pk
    w.graphs[batch,'tp8']=NS(enqueue=lambda step:None,read=packet)
    req=dict(token_ids=[[i+1]*n for i in range(batch)],plan='tp8',max_new_tokens=budget)
    print('B03/B09/B13',widths,budget,n,rate,'eos',eos,'bad',bad,end=' ')
    with patch.object(torch,'npu',NS(synchronize=lambda:None),create=True):
        try:
            res=w.infer(req,observer=observe)
            print('lens',list(map(len,res['token_ids'])),end=' ')
        except (RuntimeError,MemoryError) as ex:
            print(type(ex).__name__,str(ex).split('.')[0],end=' ')
    print(dict(ticks),'free',len(pool.free),end=' ')
    w.unpin()
    print('after_unpin',len(pool.free))
    pool.close()
    assert not vm.live
driver([1]+[6]*7,32768,124*1024,.95)
driver([1]+[6]*7,32768,124*1024,0)
driver([6]*8,32768,124*1024,.95)
driver([1,2,3,4,5,6,6,6],1024,6144,.95,((6,0),(7,1)))
driver([1,6],1024,6144,.95,bad=True)

# Local rank replacement, in-memory I/O stand-ins only.
w=TestPrefix()._chunk_worker(1)
w.pin([1,2])
data={}
with patch('hybridinfer.backends.ascend950.ds41.sync'), patch('pathlib.Path.mkdir'), patch('pathlib.Path.replace'), patch('pathlib.Path.write_text'), patch.object(torch,'save',side_effect=lambda d,p:data.update(d)):
    w.cache.store("in-memory")
receipt=json.dumps({k:data[k] for k in ('identity','hash','done')})
with patch('pathlib.Path.read_text',return_value=receipt), patch.object(torch,'load',return_value=data):
    for rank,anchor in ((0,3),(1,4),(0,4)):
        data['rank']=rank
        data['state']['anchor']=torch.tensor([[anchor]])
        try:
            w.cache.load("in-memory",[1,2])
            print('B07/B11 rank,anchor,returned',rank,anchor,w.cache.admit([1,2])[0].item())
        except ValueError as ex:
            print('B07/B11 rejected',rank,ex)
# A second process would only discover its missing rank on its local load.
workers=[TestPrefix()._chunk_worker(1) for _ in range(2)]
for rank,worker in enumerate(workers):
    worker.engine.rank=rank
    with patch('pathlib.Path.read_text',return_value=receipt), patch.object(torch,'load',return_value=data,side_effect=FileNotFoundError('simulated rank 1 gap') if rank else None):
        try:
            worker.load_prefixes([('in-memory',[1,2])])
        except FileNotFoundError as ex:
            print('B11',ex)
print('B11 published local handles per rank', [len(worker._prefix_ids) for worker in workers], 'health', [worker.health() for worker in workers])
