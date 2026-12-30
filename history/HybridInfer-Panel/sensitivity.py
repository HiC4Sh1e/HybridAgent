"""Post-hoc diagnostics, not part of the pre-registered vote."""
import json,csv,statistics as s,random
from pathlib import Path
root=Path(__file__).resolve().parent
def read(file):
    return json.loads((root/file).read_text(encoding="utf-8-sig"))
def pick(r):
    rounds={}
    for row in read("study/rounds/"+r+"/evidence/source-timings.json")["observations"]:
        if row["phase"]=="measure":
            rounds.setdefault(row["pair"],{})[row["label"]]=row
    assert all(set(d)=={"base","A","B","AA1","AA2"} for d in rounds.values())
    return list(rounds.values())
def report(r,key,unit):
    pairs=pick(r)
    def metric(rec):
        return rec["value"] if key=="main" else rec["detail"][key]
    # A and B chose the same settings. They get the same weight within a pair.
    x=[(metric(p["base"]),s.mean(metric(p[k]) for k in "AB")) for p in pairs]
    def delta(z):
        a,b=zip(*z)
        return 100*(1-s.median(b)/s.median(a))
    rng=random.Random(4128)
    seq=sorted(delta(rng.choices(x,k=len(x))) for i in range(5000))
    a,b=zip(*x)
    return [r,key,unit,len(x),s.median(a),s.median(b),delta(x),seq[124],seq[4874],sum(i>j for i,j in x)]
results=read("report/results.json")['rounds']
rows=[]
for n,keys in [(2,['main','tpot_ms','max_gap_ms','itl_p99_ms']),(5,['main','65','257','1025','3073'])]:
    r=results[n-1]['round']
    policies=[read('study/rounds/'+r+'/review/'+k+'.json')['policy'] for k in 'AB']
    assert policies[0]==policies[1]
    rows.extend(report(r,k,'ms') for k in keys)
with (root/'report/common-policy.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f)
    w.writerow(['轮次','指标或尾长','单位','配对数','原版','同配置合并','相对原版缩短%','描述区间下界%','描述区间上界%','缩短配对数'])
    w.writerows(rows)
for row in rows:print(*[round(x,4) if isinstance(x,float) else x for x in row])
