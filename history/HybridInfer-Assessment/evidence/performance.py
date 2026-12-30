"""Offline analysis. python -B performance.py PATH_TO_HYBRIDINFER. No service or device calls."""
from pathlib import Path
from math import ceil
from statistics import mean
import json, csv, gzip, sys, hashlib

bench=Path(sys.argv[1])/"benchmarks"
files={}
def records(name):
    f=bench/(name+'.jsonl.gz')
    files[f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
    with gzip.open(f,'rt',encoding='utf8') as z:
        yield from map(json.loads,z)
def dist(values):
    s=sorted(values)
    return [round(x,6) for x in (mean(s),*[s[ceil(len(s)*f)-1] for f in (.5,.9,.99)],s[-1])]
def write(name,rows):
    with Path(name).open('w',encoding='utf-8-sig',newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def pack(xs):
    return dict(zip(['mean','p50','p90','p99','max'],dist(xs)))
sums=[]
raw=[]
seen={}
for a in records('ds41-scale'):
    if a['event']=='scale_install':
        sizes=a['lengths']
    if a['event']!='scale_request' or a['phase']!='measure' or a['limit'] < 1024:continue
    n,b=a['limit'],a['batch']
    key=(a['case'],b,n,a['rep'])
    assert seen.setdefault(key,(a['output'],a['kept']))==(a['output'],a['kept'])
    assert not a['bad_ranks'] and not any(a['eos'])
    rows=[]
    for j,(kept,first) in enumerate(zip(a['kept'],a['first'])):
        count=0
        assert len(kept)==a['rounds']==len(a['stamps'])
        for active,k in enumerate(kept,1):
            assert 1<=k<=6
            count+=k
            if count>=n-1:break
        assert count>=n-1
        t=a['stamps'][active-1]-first
        assert abs(t/(n-1)-a['tpot'][j]) < 1.e-8
        rows.append(dict(case=a['case'],arm=a['arm'],batch=b,lane=j,input_tokens=sizes[j],
           hit_rate=a['hits'][j]/sizes[j],tokens=n,TTFT=first-a['begin'],TPOT=t/(n-1),
           ITL=t/active,accepted=count-active,proposed=5*active,trimmed=count-(n-1),
           emitted_per_round=(n-1)/active,rounds=active,unused_rounds=a['rounds']-active,
           finish_ms=a['stamps'][active-1]-a['begin'],batch_return_lag_ms=a['end']-a['stamps'][active-1]))
    raw+=rows
    assert abs(a['throughput']-b*n*1000/(a['end']-a['begin']))<1.e-6
    sums.append(dict(case=a['case'],batch=b,arm=a['arm'],n=len(rows),**pack([x['TPOT'] for x in rows]),
       max_packet_gap_ms=max(t-u for t,u in zip(a['stamps'],[min(a['first'])]+a['stamps'])),ttft_ms=mean(x['TTFT'] for x in rows),itl_ms=mean(x['ITL'] for x in rows),
       acceptance=sum(x['accepted'] for x in rows)/sum(x['proposed'] for x in rows),
       issued_after_finish=sum(x['unused_rounds'] for x in rows),
       max_batch_return_lag_ms=max(x['batch_return_lag_ms'] for x in rows),
       tps_card=a['throughput']/8))
assert len(seen)==5 and len(raw)==46
write('long-lanes.csv',raw)
write('long-cases.csv',sums)
ctrl=[]
for mode in ('four','five'):
    data=list(records('ds41-stock-1k-'+mode))
    for length in sorted(set(a['length'] for a in data if a['event']=='request')):
        group=[a for a in data if a["event"]=="request" and a["phase"]=="measure" and a['length']==length]
        assert len(group)==5
        for a in group:
            assert a['tokens']==1024 and a['ok'] and a['hit_rate']>=.95
            assert abs(a['tpot_ms']-a['itl_ms']/a['tokens_per_round'])<1e-6
        ctrl.append(dict(arm=mode,length=length,count=len(group),**pack([x['tpot_ms'] for x in group]),
          TTFT=mean(a['ttft_ms'] for a in group),ITL=mean(a['itl_ms'] for a in group),
          emitted=mean(a['tokens_per_round'] for a in group)))
write('stock-control.csv',ctrl)
Path('performance-sources.json').write_text(json.dumps(files,indent=2),encoding='utf8')
print('Existing 32K archive. N lanes',len(raw),'minimum hit',min(x['hit_rate'] for x in raw))
for row in sums:print(row['case'],row['batch'],row['arm'],*(round(row[k],4) for k in ['mean','p50','p90','p99','ttft_ms','itl_ms','acceptance','issued_after_finish','max_batch_return_lag_ms','tps_card']))
print('TPOT41-Stock only. Excluded warmups.',len(ctrl),'strata of five.')
