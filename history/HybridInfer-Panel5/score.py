"""Score original frozen point prices and pre-specified same-window adjustments."""
from campaign import *
from dispatch import _write
from statistics import mean,median
from calibration_stats import paired,summarize
import csv

report=Path('report')
def save(name,rows):
    with (report/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as fh:
        w=csv.DictWriter(fh,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def mix(n,f):return .7*n+.3*f
def rel(x,y):return 2*(y-x)/(y+x)
def err(x,y):return 100*abs(x-y)/abs(y)
def which(x,y):
    d=rel(x,y)
    return 'X' if d>.05 else 'Y' if d<-.05 else 'tie'
def cost(a,b,route):
    return mix(a[0] if route['regular']=='X' else b[0],a[1] if route['exception']=='X' else b[1])

def study_data(n):
    r=path(n)
    log=read(r/'evidence/source-log.json')
    t=read(f'contracts/{n}.json')
    price=read(r/'public/price.json')['base_us']
    obs=log['raw'][2:]
    prices=[[median(v) for v in row['anchor']] for row in obs]
    ratios=[[max(.4,min(2.5,v/ref)) for v,ref in zip(p,price)] for p in prices]
    vals={k:[[median(v[i] for v in row['times'][k]) for row in obs] for i in range(2)] for k in obs[0]['times']}
    trials={}
    for f,mode in enumerate(['N','F']):
        aa=sorted(abs(rel(x,y)) for x,y in zip(vals['AA1'][f],vals['AA2'][f]))[21]
        d=paired(vals['X'][f],vals['Y'][f],noise=aa,seed=4025)
        trials[mode]=dict(**d,noise=aa,anchor=median(p[f] for p in prices),base=price[f])
    trials['probes']=log['probes']
    trials['runtime']=[log['ready']-log['started'],log['finished']-log['ready']]
    trials['policy']=log['policies']
    outcomes={k:read(folder/'result.json') for k,folder in locations(n).items()}
    trials['outcomes']={m:dict(actual=o['outcome'],stats=o['stats'],sides=log['sides'][m]) for m,o in outcomes.items()}
    pts=[];votes=[];directions=[]
    for (m,j),p in judges(n).items():
        v=read(p/'verdict.json')
        q,w,claimed,audit,_=pred(v)
        pair='M3' if m=='current' else 'M2'
        sides=log['sides'][m]
        raw=[cost(q[:2],q[2:],log['policies'][sides[k]]) for k in 'AB']
        correct=(mix(*q[:2])*2.05/1.95-.7*q[2])/.3
        target=outcomes[m]['outcome']
        hits=sum(v['plans'][k]['range'][0]<=outcomes[m]['stats']['values'][k]<=v['plans'][k]['range'][1]
                 for k in 'AB' if v['plans'][k]['range'])
        brier=sum((p-int(target==k))**2 for k,p in v['probabilities'].items()) if target in ('A','B','tie') else None
        votes.append(dict(task=n,pair=pair,judge=j,decision=v['decision'],observed=target,coverage=hits,
             brier=brier,count=audit[0],answer=t['key'],sum_A=raw[0],sum_B=raw[1],
             sum_error_pct=max(err(a,b) for a,b in zip(claimed,raw)),boundary=audit[1],threshold=correct,
             boundary_error_us=abs(audit[1]-correct),boundary_error_pct=err(audit[1],correct) if abs(correct)>1e-9 else None))
        for method in ('static','live','unit','lag'):
            est=[]
            for i in range(4):
                k='XY'[i//2]; f=i%2
                z=0 if method=='static' else 1 if method=='unit' else w[i]
                hat=[q[i]*(1+z*(r[f]-1)) for r in ratios]
                if method=='lag':hat=[q[i]]+hat[:-1]
                value=median(hat);actual=median(vals[k][f]);est.append(value)
                pts.append(dict(task=n,pair=pair,judge=j,method=method,arm=k,case='NF'[f],
                        estimate=value,actual=actual,ape=err(value,actual),weight=z,
                        paired_mdape=median(err(a,b) for a,b in zip(hat,vals[k][f]))))
            for f,case in enumerate('NF'):
                a,b=est[f],est[f+2];truth=trials[case]
                directions.append(dict(task=n,pair=pair,judge=j,method=method,case=case,
                 label=truth['label'],vote=which(a,b),advantage=rel(a,b),actual=truth['delta'],
                 error_pp=100*abs(rel(a,b)-truth['delta']),
                 amp_X=err(est[1]/est[0],trials['F']['x']/trials['N']['x']),
                 amp_Y=err(est[3]/est[2],trials['F']['y']/trials['N']['y'])))
    return trials,pts,votes,directions

def analyse(limit=5):
    trials={};points=[];votes=[];dirs=[]
    for n in range(1,limit+1):
        tr,p,v,d=study_data(n)
        trials[str(n)]=tr;points+=p;votes+=v;dirs+=d
        print(n,[(k,round(tr[k]['x'],2),round(tr[k]['y'],2),tr[k]['label']) for k in 'NF'])
    group=[]
    for m in ('M2','M3','all'):
        for j in ('J3','J4'):
            for met in ('static','live','unit','lag'):
                def match(row):
                    return row['judge']==j and row['method']==met and (m=='all' or row['pair']==m)
                p=list(filter(match,points))
                d=list(filter(match,dirs))
                f=[x for x in d if x['case']=='F']
                decidable=[x for x in d if x['label']!='uncertain']
                score=summarize(p)
                z=dict(pair=m,judge=j,method=met,**score,
                  N=median(r['ape'] for r in p if r['case']=='N'),F=median(r['ape'] for r in p if r['case']=='F'),
                  amp=median(x[k] for x in f for k in ('amp_X','amp_Y')),
                  delta_pp=mean(r['error_pp'] for r in f),
                  correct=sum(x['vote']==x['label'] for x in decidable),decidable=len(decidable),
                  F_correct=sum(x['vote']==x['label'] for x in decidable if x['case']=='F'),
                  F_decidable=sum(x['case']=='F' for x in decidable),
                  same_pair_mdape=median(x['paired_mdape'] for x in p))
                group.append(z)
                if met in ('static','live') or m=='all':
                    print(m,j,met,*[round(z[k],2) for k in ['mdape','mape','N','F','amp','delta_pp','F_correct','F_decidable','correct','decidable']])
    for j in ('J3','J4'):
        v=[x for x in votes if x['judge']==j]
        print(j,'audit',sum(x['count']==x['answer'] for x in v),sum(x['sum_error_pct']<=.5 for x in v),
           sum(x['boundary_error_us']<=max(1e-9,.005*abs(x['threshold'])) for x in v),'cover',sum(x['coverage'] for x in v))
    save('forecasts',points);save('judges',votes);save('directions',dirs)
    _write(report/'results.json',dict(trials=trials,group=group))
if __name__=='__main__':analyse(*map(int,sys.argv[1:]))
