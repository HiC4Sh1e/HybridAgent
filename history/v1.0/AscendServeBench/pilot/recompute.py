"""Recompute selected historical observations from an existing local benchmark archive."""
import csv
import gzip
import hashlib
import json
import sys
from pathlib import Path
from statistics import mean


def history(root):
    files={}
    def get(name):
        p=root/("ds41-"+name)
        files[p.name]=hashlib.sha256(p.read_bytes()).hexdigest()
        return p
    def table(name):
        with get(name+".csv").open(encoding="utf8") as f:
            return list(csv.DictReader(f))
    def data(name):
        return json.loads(get(name+".json").read_bytes())
    def log(name):
        with gzip.open(get(name+".jsonl.gz"),"rt",encoding="utf8") as f:
            return list(map(json.loads,f))
    report={"source_commit":"a706f342c837c3598550e26d09ceef0acaaa3e82","source_sha256":files}
    probes={}
    for mode in ("four","five"):
        run=log(f"stock-1k-{mode}")
        probes[mode]={x["suffix"]:x["prefix_digests"] for x in run if x["event"]=="probe"}
        measured=[x for x in run if x.get("phase")=="measure" and x["event"]=="request"]
        assert len(measured)==25
        for x in measured:
            assert x["ok"] and sum(p[1] for p in x["packets"])==x["tokens"]==1024
            assert x["decode_rounds"]==len(x["speculative_decoding"]["rounds"])==171
        result={}
        for n in sorted({x["length"] for x in measured}):
            r=[x for x in measured if x["length"]==n]
            assert len(r)==5
            span=mean(x["packets"][-1][0]-x["packets"][0][0] for x in r)
            result[n]=dict(ttft_ms=mean(x["ttft_ms"] for x in r),tpot=span/1023,itl=span/171,
                           throughput=1024000/mean(x["elapsed_ms"] for x in r))
        dev={}
        for d in data(f"stock-1k-{mode}-device"):
            assert len(d["op_counts_by_rank"])==8
            for counts in d["op_counts_by_rank"]:
                assert sum(k.startswith("ag_") for k in counts)==(4 if mode=="four" else 5)
                assert all(v==(171 if k.startswith("ag_") else 1) for k,v in counts.items())
            dev[d["length"]]=[d["span_us"],d["op_us"]["ag_fused_target_40l_mx4direct_kernel"]]
        report[mode]={"requests":result,"device_span_and_body_us":dev}
    report["first_difference"]={k:next((i for i,(x,y) in enumerate(zip(a,probes["five"][k],strict=True),1)
                                         if x!=y),None) for k,a in probes["four"].items()}
    report["pool"]=[{k:float(x[k]) for k in ("window","tpot","packet_max","packet_p95","maps_in_decode")}
                    for x in table("pool-long") if x["kind"]=="pool" and x["batch"]=="8"]
    report["steady"]={}
    for arm in ("stock","stable"):
        r,=[x for x in data(arm+"-steady-device") if x["length"]==262144]
        report["steady"][arm]=[r["steady_us"],r["steady_gap_us"],r["rounds"]]
    report["scaling_b8_us"]={x["case"]:[float(x["total"]),float(x["indexed"])]
                              for x in table("scale-profile") if x["batch"]=="8"}
    r=table("indexed")
    report["index_us"]={}
    for n in (6144,65536):
        report["index_us"][n]={}
        for mode in ("tp8","rows","reindex"):
            items=[x for x in r if int(x["length"])==n and x["mode"]==mode]
            assert len(items)==8
            report["index_us"][n][mode]={k:sum(float(x[k]) for x in items) for k in ("total","score","select_q","exchange")}
    report["layer_check"]={}
    for name in ("select","rows"):
        r=table("scale-"+name+"-probe")
        err=[float(x["dual_relative_l2"]) for x in r if x["case"]=="overlap"]
        report["layer_check"][name]=[len(r),sum(float(x["dual_relative_l2"])>0 for x in r),
                                     len(err),sum(i>0 for i in err),max(err)]
    all_rows=log("scale-rows")
    r=[x for x in all_rows if x["event"]=="screen_decode" and x["kernel"]=="flow_dual"]
    report["flow_dual_mismatch_including_warmups"]=[sum(x["bad_ranks"]>0 for x in r),len(r)]
    return report


if __name__=="__main__":
    if len(sys.argv)!=2:
        sys.exit("python pilot/recompute.py PATH_TO_ARCHIVED_BENCHMARKS")
    print(json.dumps(history(Path(sys.argv[1])),indent=2,allow_nan=False))
