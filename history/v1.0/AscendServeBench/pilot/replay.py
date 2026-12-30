"""Reproduce all three synthetic exercises offline with Python 3.10+."""
import csv
import json
from pathlib import Path
from itertools import permutations
import runpy

ROOT=Path(__file__).parent/"input"
Server=runpy.run_path(str(ROOT/"slots.py"))["Server"]


class Guarded:
    """Teaching control only, single-threaded, scoped cancellation by attempt."""
    def __init__(self):
        self.requests = {}
        self.out = []

    def start(self, user, key):
        if self.requests:
            raise ValueError("full")
        token = object()
        self.requests[0] = (user, key, token)
        def cancel():
            if self.requests.get(0, (None, None, None))[2] is token:
                self.requests.pop(0)
                return True
            return False
        def finish(text):
            if cancel():
                self.out.append((user, key, text))
        return finish, cancel


def run():
    d={}
    with (ROOT/"rounds.csv").open(encoding="utf8") as src:
        for r in csv.DictReader(src):
            span=float(r['last_ms'])-float(r['first_ms'])
            n=int(r['tokens'])-1
            v=int(r['verification_rounds'])
            accepted=int(r['accepted'])
            assert n == v + accepted and r["output_id"]=="same"
            d[r["arm"]]=dict(span_ms=span, tpot_ms=span/n, itl_ms=span/v,
                             per_packet_ms=span/int(r["deliveries_after_first"]),
                             tokens_per_round=n/v, acceptance=accepted/int(r["draft"]))
    with (ROOT/"routes.csv").open(encoding="utf8") as src:
        for r in csv.DictReader(src):
            n=int(r["correct_and_on_time"])
            assert int(r['completed'])+int(r['timeout'])==int(r['arrivals'])
            d[r['plan']]=dict(goodput=n/int(r["window_s"]), compliant=n/int(r["arrivals"]))
    from statistics import mean, stdev
    timings={}
    with (ROOT/"paths.csv").open(encoding="utf8") as src:
        for row in csv.DictReader(src):
            assert int(row["rounds"])==341
            timings.setdefault(row["pair"],{})[row["path"]]=float(row["span_ms"])
    diffs=[(v["service"]-v["loop"])*1000/341 for v in timings.values()]
    assert len(diffs)==4
    # Illustration for four independent Gaussian paired differences with df=3.
    margin=3.182446305*stdev(diffs)/2
    d["paths"]=dict(delta_us=diffs,mean_us=mean(diffs),
                    illustrative_ci95_us=[mean(diffs)-margin, mean(diffs)+margin])
    failures=[]
    for same in (False, True):
        for order in sorted(set(permutations("aabb"))):
            args=("A",1) if same else ("B",2)
            s=Server()
            a=s.start("A",1)
            s.cancel(1)
            b=s.start(*args)
            for k in order:
                a("old") if k=="a" else b("new")
            if s.requests or s.out!=[(*args,"new")]:
                failures.append(dict(same_key=same, order="".join(order), out=s.out))
    assert len(failures)==6
    total=0
    for same in (False,True):
        for order in sorted(set(permutations("aabbc"))):
            fixed=Guarded()
            args=("A",1) if same else ("B",2)
            a,c=fixed.start("A",1)
            c()
            b,_=fixed.start(*args)
            for k in order:
                if k=="a": a("old")
                elif k=="b": b("new")
                else: c()
            assert not fixed.requests and fixed.out==[(*args,"new")]
            total+=1
    assert total == 60
    d["callback"]=dict(original_cases=12,original_failures=failures,fixed_cases=total,fixed_failures=0)
    return d


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
