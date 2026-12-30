"""Describe dependence by task. Exploratory, not an independent population test."""
from summarize import *
import csv
def compute():
    d=read(report/'records.json')
    m=[]
    for j in ['J0','J2','J3']:
        rows=[x for x in d['points'] if x['j']==j and x['x']]
        bins=[x for x in d['bins'] if x['j']==j]
        votes=[x for x in d['votes'] if x['j']==j and x['error'] is not None]
        labels=[x for x in votes if x['brier'] is not None]
        err=[x['err'] for x in rows]
        tasks=sorted({x['task'] for x in rows})
        leave=[median(x['err'] for x in rows if x['task']!=t) for t in tasks]
        signs=sum(x['d']*(next(t[7] for t in d['trials'] if x['task']==t[0]))>0 for x in votes)
        record=dict(j=j,n=len(rows),med=median(err),avg=mean(err),bin_med=median(abs_pct(x['est'],x['x']) for x in bins),
                    inside=sum(bool(x['covered']) for x in rows),width=100*median(x['width'] for x in rows if x['width']),
                    delta=mean(x['error'] for x in votes),signs=signs,labels=len(labels),
                    brier=mean(x['brier'] for x in labels) if labels else None,leave=leave)
        print(j,' '.join(f'{k}={round(v,5)}' for k,v in record.items() if type(v) in [int,float]),[round(x,2) for x in leave])
        m.append(record)
    grades=read(report/'grades.json')
    print('M2 C1+C2 against M1, M0')
    for k in ['M2','M1','M0','P']:
        print(k,[sum(x[3:5]) for x in grades[k]['scores']])
    with (report/'grades.csv').open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            if row['error']:print(row['task'],row['version'],row['error'])
    _write(report/'metrics.json',m)
if __name__=='__main__':
    from dispatch import _write
    compute()
