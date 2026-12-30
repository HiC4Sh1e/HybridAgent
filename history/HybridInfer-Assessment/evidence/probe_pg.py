"""CPU only. All injected faults use in-memory captures or fake workers."""
import csv
import gzip
import io
import json
import math
from pathlib import Path
from statistics import mean
import sys
from types import SimpleNamespace as NS

root = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[2] / "work/stock-1k-26/HybridInfer"
sys.path.insert(0, str(root))
from benchmarks.ds41_device import summarize
from benchmarks.ds41_stock_1k_report import check_device
from benchmarks.ds41_tpot41_update import order_report
from hybridinfer.backends.ascend950 import ds41_runtime as rt
from hybridinfer.models.ds41 import validate

bench = root / "benchmarks"
def records(tag, event=None):
    with gzip.open(bench / f"ds41-{tag}.jsonl.gz", "rt", encoding="utf-8") as stream:
        return [r for r in map(json.loads, stream) if event is None or r.get("event") == event]

def devices(tag):
    return json.loads((bench / f"ds41-{tag}-device.json").read_text("utf8"))

print("P03 G07 | paired runs, 64 outputs per replay")
for tag in ("initial","optimized"):
    data = records("pair-"+tag)
    for n in sorted({r["length"] for r in data if r["event"] == "request"}):
        values = {}
        for mode in ("local","rows"):
            samples = [r for r in data if r["event"]=="request" and r["length"]==n
                       and r["mode"]==mode and r["phase"]=="measure"]
            assert len(samples)==8 and all(r["ok"] and r["hits"]==n-128 for r in samples)
            assert all(sum(p[1] for p in r["packets"])==64 for r in samples)
            values[mode] = mean((r["packets"][-1][0]-r["packets"][0][0])/63 for r in samples)
        idx = next(r for r in data if r["event"]=="indices" and r["length"]==n)
        print(tag,n, *(round(v,6) for v in values.values()), "gain_pct",round(100*(1-values["rows"]/values["local"]),3),
              "packet_fields",idx["packet_differences"],"L20",idx["max_different_ids"]["20"])
order = records("order-optimized")
print("same ordinal prefix", order_report(order))
r = next(r for r in order if r.get("length")==65536 and r["suffix"]==128)
print("64K replay first kept", [a[0] for a in r["kept"]],"output_digest_count",len(set(r["output_digests"])))
print("P01 P05 P06 P07 P08 P09 | old batch graph, averages per layer across measured rounds")
rankdata = records("scale-ranks")
for case in ("6K","512K","mixed"):
    group = [r for r in rankdata if r["batch"]==8 and r["case"]==case]
    assert len({(r["rank"],r["layer"]) for r in group})==8*40
    metrics = {}
    for name in ("attn_us","moe_us","normal_wait_local_us","normal_poll_us","moe_poll_us"):
        sums = [sum(r[name] or 0 for r in group if r["rank"]==i) for i in range(8)]
        metrics[name] = [round(mean(sums),2), round(max(sums),2), sums.index(max(sums))]
    experts = [r["experts"] for r in group]
    print(case,"mean/max/argmax",metrics, "experts_layer_mean_max_ratio",round(mean(experts),4),max(experts),round(max(experts)/mean(experts),4))
for tag in ("scale-screen","scale-rows"):
    rows = records(tag)
    for kind in ("screen_index","screen_decode"):
        subset = [r for r in rows if r["event"]==kind]
        for k in sorted({r["kernel"] for r in subset}):
            vals = [r for r in subset if r["kernel"]==k]
            print(tag,kind,k,"bad_ranks_nonzero",sum(bool(r["bad_ranks"]) for r in vals),len(vals))
    for case,b in (("6K",8),("512K" if tag=="scale-screen" else "524288",8),("512K",4)):
        subset=[r for r in rows if r["event"]=="screen_decode" and r["case"]==case and r["batch"]==b and r["rep"]>0]
        if not subset: continue
        speed={}
        for k in sorted({r["kernel"] for r in subset}):
            vals=[r for r in subset if r["kernel"]==k]
            if "dual" not in k:
                speed[k]=sum(r["tokens"] for r in vals)/sum(r["ms"] for r in vals)
        print(case,b,"gain_pct", {k:round(100*(v/speed["auto"]-1),3) for k,v in speed.items()})
for tag in ("scale-select","scale-rows"):
    with (bench/f"ds41-{tag}-probe.csv").open(encoding="utf8") as f:
        rows=list(csv.DictReader(f))
    for case in ("same","overlap","independent"):
        vals=[r for r in rows if r["case"]==case]
        print(tag,case,"experts",min(float(r["experts"]) for r in vals),max(float(r["experts"]) for r in vals),
              "wire/dual relative_L2_nonzero",*[sum(float(r[k+"_relative_l2"])>0 for r in vals) for k in ("wire","dual")])
for tag in ("scale","scale-check"):
    req=records(tag,"scale_request")
    print(tag,"request_batches_by_limit",{l:sum(r["limit"]==l for r in req) for l in (64,1024,32768)})
    for r in req:
        if r["limit"]!=32768 or r["batch"]!=8: continue
        def completion(kept):
            total=1
            for i,x in enumerate(kept):
                total+=x
                if total>=32768:return i+1
            raise ValueError("truncated")
        ends=list(map(completion,r["kept"]))
        tpot=[(r["stamps"][i-1]-f)/32767 for i,f in zip(ends,r["first"],strict=True)]
        assert all(abs(x-y)<1e-6 for x,y in zip(tpot,r["tpot"],strict=True))
        print(r["case"],r["arm"],"end_round",ends,"idle",sum(max(ends)-x for x in ends),
              "spread_ms",round(r["stamps"][max(ends)-1]-r["stamps"][min(ends)-1],3),
              "max_TPOT_ms",round(max(tpot),6),"e2e_tok_s",round(8000*32768/(r["end"]-r["begin"]),3))

print("G01 G02 G03 | device summary archive")
for tag in ("five-stock","five-initial","five-optimized","stock-1k-five","stock-1k-four"):
    for d in devices(tag):
        print(tag,d["length"],"mean/max/busy/gap_us",*[d[key] for key in ("span_us","max_span_us","busy_us","uncovered_us")],
              "target_us",next(v for k,v in d["op_us"].items() if "target_40l" in k),
              "rounds",d["rounds"],"count_rows",len(d.get("op_counts_by_rank",[])))

# Mimic pathlib in memory. Exercise the complete reducer without writing to the snapshot.
trace = records("five-optimized","device_trace")[0]
ops = list(devices("five-optimized")[0]["op_us"])
class Capture:
    def __init__(self,counts,rank=None): self.counts,self.rank=counts,rank
    def __truediv__(self,name):
        return Capture(self.counts,int(name[5:])) if name.startswith("rank-") else self
    def read_text(self):
        return json.dumps(trace)+"\n"+json.dumps({"event":"completed"})
    def rglob(self,pattern): return [self]
    def open(self,**kw):
        tasks=["hcom_allreduce"]+ops*self.counts[self.rank]
        return io.StringIO("OP Type,Task Type,Stream ID,Task Start Time(us),Task Duration(us)\n"+
                           "".join(f"{k},AI_CORE,1,{2*i},1\n" for i,k in enumerate(tasks)))
for counts in ([11]*8,[10]+[11]*7,[10,12]+[11]*6):
    d=summarize(Capture(counts))[0]
    print("synthetic ascend950 counts",counts,"ACCEPT",d["rounds"],d["tasks_per_round"],"per_rank_counts", "op_counts_by_rank" in d)
stock=devices("stock-1k-five")
data={"version":"five","traces":{d["length"]:d["rounds"] for d in stock}}
check_device(stock,data)
for k in stock[0]["op_counts_by_rank"][0]:
    if k.startswith("ag_"):stock[0]["op_counts_by_rank"][0][k]-=1
try: check_device(stock,data)
except ValueError as e:print("stock-1k-five rank0 minus one round REJECT",e)
else:raise AssertionError("expected rejection")

print("G08 | freshly created mock workers, real load_prefixes and prepare_chunks prefill guard")
class ReachedPrefill(Exception): pass
class FakeBank:
    def load(self,path,ids): self.tokens=tuple(list(ids))
    def admit_chunks(self,*args,**kw):raise ReachedPrefill
def fake_worker(tokens):
    w=object.__new__(rt.DeepSeekBatch)
    w.engine=NS(journal=NS(cap=65536),cfg=NS(vocab_size=256))
    w._check=lambda:None
    w.cache=FakeBank()
    w.lanes=[w.engine]
    w.graphs={(1,"tp8"):None}
    w.batch_mode="tp8"
    h=w.load_prefixes([("mock",tokens)])
    return w,h
old,h=fake_worker([7,8])
for t in ([7,8],[7,9]):
    new,h2=fake_worker(t)
    try:next(new.prepare_chunks([[5]],prefix_ids=h))
    except ReachedPrefill:status="REACHED_PREFILL"
    except ValueError as e:status=str(e)
    print(t,"same_handle",h==h2,"same_object",old.cache.tokens is new.cache.tokens,status)

print("P10 G10 | call real reset dispatcher with no physical lanes")
for lengths in ([6144,6144],[65535,65535],[65536,65536],[524288,524288],[524289,524289],[6144,524288],[524288,6144]):
    w=object.__new__(rt.DeepSeekBatch)
    w._check=lambda:None
    w.cache=NS(generation=0)
    w.prepared_generation=0
    w.starts=[(n+1024,) for n in lengths]
    w.lanes=[]
    w.fusion="adaptive"
    w.batch_long_index="v19"
    w.graphs={(2,p):p for p in ("tp8","both","both_v11","both_v13","both_v19","lanes_v13_v19")}
    print(lengths,w.reset())
for n in (524276,524277,524288):
    try:validate([1]*n,256,526336,1024+4)
    except ValueError as e: print("five_rows",n,"REJECT",e)
    else:print("five_rows",n,"ACCEPT")

print("P04 G05 G09 | constructed CPU examples only")
def partial(part):
    if not part:return (-math.inf,0.,0.)
    m=max(x for x,_ in part)
    return m,sum(math.exp(x-m) for x,_ in part),sum(math.exp(x-m)*v for x,v in part)
def merge(parts):
    p=[partial(r) for r in parts]
    m=max(i for i,_,_ in p)
    if not math.isfinite(m):return None
    return sum(math.exp(i-m)*n for i,_,n in p)/sum(math.exp(i-m)*z for i,z,_ in p)
a=[(1000.,1.),(999.,3.)]
b=[(1004.,8.)]
print("softmax",merge([a,b,[]]),"single",merge([a+b]),"bad_local_mean",(merge([a])+merge([b]))/2,"empty",merge([[],[]]))
for name,x,y in (("same",[1,2],[1,2]),("partial",[1,2],[2,3]),("disjoint",[1,2],[3,4]),
                 ("reverse",[1,2],[2,1]),("dup",[1,1],[1,2]),("page",[16383,16384],[16384]),("empty",[],[2])):
    unique=list(dict.fromkeys(x+y))
    assert all([unique[unique.index(t)] for t in s]==s for s in [x,y])
    print(name,"logical/unique_B",1024*(len(x)+len(y)),1024*len(unique))
for tiles in (0,1,29,30,31,8209):
    for lanes in (10,30):
        sizes=[(i+1)*tiles//lanes-i*tiles//lanes for i in range(lanes)]
        assert sum(sizes)==tiles and max(sizes)-min(sizes)<=1
        print("tiles",tiles,"lanes",lanes,"empty",sizes.count(0),"max",max(sizes))
