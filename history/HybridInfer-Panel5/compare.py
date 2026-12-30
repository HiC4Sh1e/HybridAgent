"""Secondary robustness checks. The five tasks are the unit of resampling."""
from campaign import *
from dispatch import _write
import csv
from statistics import median,mean
from score import report

def go():
    points=list(csv.DictReader((report/'forecasts.csv').open(encoding='utf-8-sig')))
    votes=list(csv.DictReader((report/'judges.csv').open(encoding='utf-8-sig')))
    changes={}
    for j1,s1,j2,s2 in [('J3','static','J3','live'),('J4','static','J4','live'),
                        ('J3','static','J4','static'),('J3','live','J4','live')]:
        def groups(j,s):
            return [[float(x['ape']) for x in points if x['judge']==j and x['method']==s and int(x['task'])==i] for i in range(1,6)]
        a,b=groups(j1,s1),groups(j2,s2)
        assert all(len(x)==8 for x in a+b)
        def diff(idx):
            return median(v for i in idx for v in b[i])-median(v for i in idx for v in a[i])
        rng=random.Random(15842)
        boot=sorted(diff(rng.choices(range(5),k=5)) for _ in range(3000))
        label=f'{j1}.{s1} to {j2}.{s2}'
        changes[label]=dict(delta=diff(range(5)),ci=[boot[74],boot[2924]],by_task=[diff([i]) for i in range(5)])
        print(label,[round(x,2) for x in [diff(range(5)),boot[74],boot[2924],*changes[label]['by_task']]])
    for j in ('J3','J4'):
        for met in ('static','live'):
            def per(m):
                return [[float(x['ape']) for x in points if x['judge']==j and x['pair']==m and x['method']==met and int(x['task'])==i] for i in range(1,6)]
            a,b=per('M2'),per('M3')
            assert all(len(x)==4 for x in a+b)
            rng=random.Random(15842)
            boot=sorted(diff(rng.choices(range(5),k=5)) for _ in range(3000))
            changes[f'{j}.{met} M3-M2']=dict(delta=diff(range(5)),ci=[boot[74],boot[2924]],by_task=[diff([i]) for i in range(5)])
        v=[float(x['brier']) for x in votes if x['judge']==j and x['brier']]
        changes[j]=dict(brier=mean(v) if v else None,n=len(v))
        print(j,changes[j])
    _write(report/'changes.json',changes)
if __name__=='__main__':go()
