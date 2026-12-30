"""Offline consistency and comparison tables. Does not run candidates."""
from prepare import *
from dispatch import _write
import csv,statistics,json,tempfile
from statistics import median,mean
from measure import verify
from followup import apply
dest=Path('report')
dest.mkdir(exist_ok=True)
def export(name,rows):
    with (dest/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(rows)
def main(n=5):
    status=panel.status(study)
    results=[]
    observations=[['task','pair','role','side','group_median','time1','time2','time3']]
    ratings=[['task','judge','decision','observed','pA','pB','pTie','brier','A_range','B_range','A_covered','B_covered']]
    table=[['task','A','B','base','A_median','B_median','relative%','ci_lo','ci_hi','AA_noise','outcome','judge0','judge1','judge2','runtime_s']]
    for i in range(1,n+1):
        k=f'r{i:03}'
        r=study/'rounds'/k
        f,b,v,a=gate.approved(r);z=verify(r)
        records=sealed(Path('records'),k)
        h=sealed(Path('hidden'),str(i))
        assert h['task']==f['public'] and h['plan']==sha(Path('plan.md'))
        assert tree(Path('skills/ascend-serving-eval'))==f['guided']
        assert tree(Path('old/ascend-design-review'))==f['reviewer']
        arms={x:('P' if f['tickets'][e]['arm']=='plain' else 'M0') for x,e in b['sides'].items()}
        ex=Path('extra')/k
        assert records['held']==tree(ex)
        for ticket,meta in sealed(ex,'index').items():
            p=ex/ticket
            assert all(sha(p/name)==digest for name,digest in f['public'].items())
            assert sha(p/'instructions.md')==f['instructions']
            version=meta['ver']
            with tempfile.TemporaryDirectory() as td:
                q=Path(td)/'guide'
                shutil.copytree(Path('skills' if version[0]=='M' else 'old')/'ascend-serving-eval',q)
                if version[1]=='1':apply(q,h['signals'])
                assert tree(q)==tree(p/'guide')
        log=read(r/'evidence/source-log.json')
        runner=read(r/'evidence/runner.json')
        assert log['contract']==h and f['at']<=b['at']<=a['at']<=log['started'] and records['at']<=log['started']
        assert log['archive']==sha(Path('source.zip'))
        assert all(sha(Path(p))==d for p,d in log['scripts'].items())
        assert runner['outcomes']==log['outcomes']
        assert [{key:row[key] for key in ['id','pair','label','workload','value']} for row in log['observations'] if row['phase']=='formal']==runner['samples']
        for x in log['observations']:
            times=x['detail']['times']
            assert len(times)==3 and median(times)==x['value']
            observations.append([k,x['pair'],x['label'],x['who'],x['value'],*times])
        stats=z['stats']
        outcome=z['outcome']
        values=stats['values'] if stats else {'A':None,'B':None}
        base=median(row['value'] for row in log['baseline'] if not row['warm']) if log['baseline'] else None
        dif=200*(values['B']-values['A'])/sum(values.values()) if stats else None
        lo,hi=[100*c for c in stats['ci']] if stats else [None,None]
        noise=stats and 100*stats['noise']
        judges={}
        for j,where,version in [('J0','main','old/ascend-design-review'),('J1','mirror','previous'),('J2','shadow','challenger')]:
            d=(r/'review' if where=='main' else Path(where)/k)
            assert tree(d/'rubric')==tree(Path(version))
            if where!='main':
                assert records['mirrors'][where]==tree(d)
                assert all(sha(d/p)==sha(r/'review'/p) for p in [*f['public'],'A.json','B.json'])
            vote=gate.validate(read(d/'verdict.json'),f['config'])
            probs=vote['probabilities']
            bs=sum((w-int(key==outcome))**2 for key,w in probs.items()) if outcome in probs else None
            ranges=[vote['plans'][s]['range'] for s in 'AB']
            coverage=[None if not m or not stats else m[0]<=values[l]<=m[1] for m,l in zip(ranges,'AB')]
            judges[j]=dict(vote=vote['decision'],probs=probs,brier=bs,coverage=coverage,ranges=ranges)
            ratings.append([k,j,vote['decision'],outcome,probs['A'],probs['B'],probs['tie'],bs,*ranges,*coverage])
        elapsed=log['finished']-log['started']
        table.append([k,arms['A'],arms['B'],base,values['A'],values['B'],dif,lo,hi,noise,outcome,*[doc['vote'] for doc in judges.values()],elapsed])
        results.append(dict(k=k,arms=arms,metric=f['config']['metric'],base=base,values=values,diff=dif,ci=[lo,hi],outcome=outcome,judges=judges,noise=noise,check=log['outcomes'],elapsed=elapsed))
    export('observations',observations);export('reviewers',ratings);export('metrics',table)
    _write(dest/'results.json',dict(status=status,trials=results))
    for t in table[1:]:print(*[round(v,4) if type(v)==float else v for v in t])
def grades(keys=('u11','u12','u31','u32','u51','u52')):
    rows=[['round','version','reader','paper','bits','score','evidence','objection']]
    by={}
    for u in keys:
        d=Path('readers')/u
        mapping=sealed(Path('records'),u)
        t=tree(d)
        t.pop('scores.json')
        assert t==mapping['tree']
        result=read(d/'scores.json')
        assert set(result)==set(mapping['mapping'])
        for key,x in mapping['mapping'].items():
            q=read(d/(key+'.json'))
            assert read(x['path'])==q['paper'] and sha(Path(x['path']))==x['hash']
            role=x['role'];kind=role.startswith('J')
            item=result[key]
            bits=item['bits']
            assert len(bits)==(4 if kind else 6) and set(bits)<={0,1}
            by.setdefault((x['k'],role),[]).append(bits)
            rows.append([x['k'],role,u,key,''.join(map(str,bits)),sum(bits),item['basis'],item['error']])
    assert all(len(x)==2 for x in by.values())
    points={k:[mean(z) for z in zip(*v)] for k,v in by.items()}
    report={}
    for role in ['P','O0','O1','M0','M1','J0','J1','J2']:
        detail={k:p for (k,r),p in sorted(points.items()) if r==role}
        cols=list(map(sum,zip(*detail.values())))
        report[role]=dict(sums=cols,detail=detail)
        print(role,cols,sum(cols))
    agrees={}
    for isjudge in [True,False]:
        vals=[v for (k,r),v in by.items() if r.startswith('J')==isjudge]
        yes=sum(int(x==y) for a,b in vals for x,y in zip(a,b))
        agrees['judge' if isjudge else 'expert']=[yes,len(vals)*len(vals[0][0])]
    print(agrees)
    _write(dest/'grades.json',dict(rows=report,agreement=agrees))
    export('grades',rows)
if __name__=='__main__':main();grades()
