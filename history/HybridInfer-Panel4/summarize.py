"""Verify the issued packets and recompute unrounded costs without executing any proposal."""
from campaign import *
from dispatch import _write
from readers import papers
import csv,statistics,math
from statistics import mean,median
from measure import verify
report=Path('report')
report.mkdir(exist_ok=True)
def table(name,rows):
    with (report/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(rows)
def mix(xs):return sum(i*x/10 for i,x in enumerate(xs,1))
def rel(a,b):return 200*(b-a)/(a+b)
def abs_pct(est,x):return abs(est-x)*100/x
def score(limit=5):
    rows=[['task','A','B','vote','result','A_us','B_us','d_pct','lo','hi','noise_pct','seconds']]
    bets=[['task','judge','decision','outcome','pA','pB','pTie','Brier','d_pred','d_observed','error_pp','arithmetic_hits','aggregates_correct','denied']]
    points=[['task','judge','side','predicted','observed','APE','in_range','width/actual','recalculated','mix_error_pct']]
    bins=[['task','judge','side','cell','weight','estimate','median','APE']]
    checks=[['task','judge','question','prediction','target','relative_error_pct']]
    stats=[];votes=[];vals=[];cells=[]
    for n in range(1,limit+1):
        r=path(n);k=r.name;f,b,v,a=gate.approved(r);z=verify(r)
        pre=sealed(Path('locks'),k);lock=sealed(Path('locks'),k+'-review')
        c=read(f'contracts/{n}.json')
        assert pre['contract']==sha(Path(f'contracts/{n}.json')) and pre['plan']==sha(Path('plan.md'))
        assert pre['inputs']==f['public']==tree(Path('inputs')/k)
        assert pre['pack']==tree(Path('packs')/k)
        assert tree(Path('packs')/k/'ascend-serving-eval')==f['guided']
        assert tree(REVIEWERS['J3'])==f['reviewer']
        assert read(r/'board/shared_board.json')['stage']=='finished'
        log=read(r/'evidence/source-log.json')
        assert pre==log['contract'] and log['archive']==sha(Path('source.zip'))==pre['source']
        assert pre['time']<=f['at']<=b['at']<=a['at']<=lock['at']<=log['started']
        assert all(sha(Path(p))==s for p,s in log['scripts'].items())
        runner=read(r/'evidence/runner.json')
        assert log['outcomes']==runner['outcomes']
        formal=[x for x in log['observations'] if x['phase']=='formal']
        assert runner['samples']==[{field:x[field] for field in ('id','pair','label','workload','value')} for x in formal]
        for row in log['observations']:
            d=row['detail']
            assert len(d['times'])==3 and d['times']==[mix(col) for col in d['detail']]
            assert median(d['times'])==row['value']
        measured=z['stats']
        arms={s:('P' if f['tickets'][t]['arm']=='plain' else 'M2') for s,t in b['sides'].items()}
        docs=papers(n)
        t=measured['values'] if measured else {'A':None,'B':None}
        obs=rel(t['A'],t['B']) if measured else None
        ci=[x*100 for x in measured['ci']] if measured else [None,None]
        noise=measured['noise']*100 if measured else None
        rows.append([k,arms['A'],arms['B'],v['decision'],z['outcome'],t['A'],t['B'],obs,*ci,noise,log['finished']-log['started']])
        print(rows[-1])
        for j,p in judges(r).items():
            assert lock['judges'][j]==tree(p) and tree(p/'rubric')==tree(REVIEWERS[j])
            assert all(sha(p/x)==sha(r/'review'/x) for x in [*pre['inputs'],'A.json','B.json'])
            vote=gate.validate(read(p/'verdict.json'),f['config'])
            q=predictions(vote)
            hits=adds=0
            for i,(est,actual) in enumerate(zip(q[3],c['answer']),1):
                err=abs_pct(est,actual)
                hits+=int(err<=0.5)
                checks.append([k,j,i,est,actual,err])
            for i,side in enumerate('AB'):
                x=t[side];estimate=q[2][i];rg=vote['plans'][side]['range']
                covered=rg[0]<=x<=rg[1] if rg and x else None
                width=(rg[1]-rg[0])/x if rg and x else None
                err=abs_pct(estimate,x) if x else None
                add=abs_pct(mix(q[i]),estimate)
                adds+=int(add<=0.5)
                points.append([k,j,side,estimate,x,err,covered,width,mix(q[i]),add])
                vals.append(dict(task=k,j=j,side=side,x=x,estimate=estimate,err=err,covered=covered,width=width,add=add))
                if measured:
                    groups=[list(map(median,zip(*row['detail']['detail']))) for row in formal if row['label']==side]
                    for a1,(est,col) in enumerate(zip(q[i],zip(*groups)),1):
                        y=median(col)
                        bins.append([k,j,side,a1,a1/10,est,y,abs_pct(est,y)])
                        cells.append(dict(task=k,j=j,side=side,cell=a1,est=est,x=y))
            probs=vote['probabilities']
            bs=sum((val-int(z['outcome']==a1))**2 for a1,val in probs.items()) if measured and z['outcome'] in probs else None
            diff=rel(*q[2]);error=abs(diff-obs) if measured else None
            denied=sum(x['permit']=='none' for x in vote['plans'].values())
            bets.append([k,j,vote['decision'],z['outcome'],probs['A'],probs['B'],probs['tie'],bs,diff,obs,error,hits,adds,denied])
            votes.append(dict(task=k,j=j,decision=vote['decision'],actual=z['outcome'],brier=bs,d=diff,error=error,hits=hits,adds=adds,deny=denied))
    for name,data in zip(['trials','forecasts','estimates','bins','arithmetic'],[rows,bets,points,bins,checks]):table(name,data)
    _write(report/'records.json',dict(votes=votes,points=vals,bins=cells,trials=rows[1:]))
    for j in REVIEWERS:
        p=[x for x in vals if x['j']==j and x['x']]
        if not p:continue
        v=[x for x in votes if x['j']==j]
        bs=[x['brier'] for x in v if x['brier'] is not None]
        print(j,'MdAPE',median(x['err'] for x in p),'deltaMAE',mean(x['error'] for x in v if x['error'] is not None),'audit',sum(x['hits'] for x in v),'mix',sum(x['adds'] for x in v),'BS',mean(bs) if bs else None)
if __name__=='__main__':score(int(sys.argv[1]) if len(sys.argv)>1 else 5)
