"""Sensitivity only: sequential bias correction uses earlier tasks, never duplicates of this one."""
from summarize import *
def project():
    d=read(report/'records.json')
    rows=[['task','side','actual','J0','J2','J3','blind_median','J3_running','median_running','J3_past_ratio','median_past_ratio']]
    prev={'J3':[],'median':[]}
    for t in d['trials']:
        n=t[0]
        ratios={k:[] for k in prev}
        for s in 'AB':
            p={x['j']:x for x in d['points'] if x['side']==s and x['task']==n}
            actual=p['J3']['x']
            if not actual:continue
            points=[p[k]['estimate'] for k in ['J0','J2','J3']]
            med=median(points)
            factors={k:max(.67,min(1.5,median(q))) if q else 1 for k,q in prev.items()}
            rows.append([n,s,actual,*points,med,points[2]*factors['J3'],med*factors['median'],*factors.values()])
            ratios['J3'].append(actual/points[2]);ratios['median'].append(actual/med)
        for k,obs in ratios.items():
            if obs:prev[k].append(median(obs))
    table('sequential',rows)
    for i in range(3,9):
        if len(rows)<2:break
        print(rows[0][i],median(abs_pct(x[i],x[2]) for x in rows[1:]),mean(abs_pct(x[i],x[2]) for x in rows[1:]))
if __name__=='__main__':project()
