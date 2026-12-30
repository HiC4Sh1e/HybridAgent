"""Recompute cross-version contrasts and supplemental evidence from unrounded records."""
from summarize import *
from measure import calculate
from statistics import mean,median
def contrast():
    g=read(dest/'grades.json')['rows']
    rows=[['metric','round','O0','O1','M0','M1','method_base','method_followup','followup_old','followup_new','method','followup','interaction']]
    for name,cols in [('FTD',[0,1,2]),('C1C2',[3,4]),('V',[5]),('all',range(6))]:
        data=[]
        for n in range(1,6):
            key=f'r{n:03}'
            a,b,c,d=[sum(g[arm]['detail'][key][i] for i in cols) for arm in ['O0','O1','M0','M1']]
            data.append([a,b,c,d,c-a,d-b,b-a,d-c,(c+d-a-b)/2,(b+d-a-c)/2,d-c-b+a])
            rows.append([name,key,*data[-1]])
        rows.append([name,'sum',*map(sum,zip(*data))])
        print(rows[-1])
    export('effects',rows)
    trials=read(dest/'results.json')['trials']
    summary=[['version','n','correct','Brier','intervals','covered','mean_width/actual','common_width/actual','papers_with_objection']]
    scores=list(csv.DictReader((dest/'grades.csv').open(encoding='utf-8-sig')))
    for role in ('J0','J1','J2'):
        covered=[];width=[];common=[];bs=[];correct=[]
        for x in trials:
            row=x['judges'][role]
            if row['brier'] is not None:
                bs.append(row['brier'])
                correct.append(int(row['vote']==x['outcome']))
            for side,r,ok in zip('AB',row['ranges'],row['coverage']):
                if r is None: continue
                w=(r[1]-r[0])/x['values'][side]
                covered.append(int(ok));width.append(w)
                if all(v['ranges']['AB'.index(side)] for v in x['judges'].values()):common.append(w)
        summary.append([role,len(bs),sum(correct),mean(bs),len(width),sum(covered),mean(width),mean(common),len({v['round'] for v in scores if v['version']==role and v['objection']})])
        print(summary[-1])
    export('calibration',summary)
def check_sup():
    from service import summarize
    d=read('records/service.json')
    assert d['stats']==summarize(d['rows']) and len({x['digest'] for x in d['rows']})==1
    times=[['version','request','tick0','TTFT_median_ms','TTFT_min_ms','TTFT_max_ms']]
    for v in ['branch','original']:
        z=[x for x in d['rows'] if x['label']==v and x['pair']>0]
        assert len(z)==12 and len({tuple(x['first_ticks']) for x in z})==1
        print(v,z[0]['first_ticks'],[round(median(col),3) for col in zip(*(x['first_ms'] for x in z))])
        for i,col in enumerate(zip(*(x['first_ms'] for x in z))):
            times.append([v,i,z[0]['first_ticks'][i],median(col),min(col),max(col)])
    export('first_tokens',times)
    for tag in ['stats','queue']:
        d=read('records/'+tag+'_ablation.json')
        if tag=='stats':
            assert d['approved']==sha(Path('study/rounds/r004/implementation/A/candidate.py'))
            items={'stats':d['stats']}
        else:
            assert d['source']==sha(Path('integrated/hybridinfer/core/scheduler.py'))
            items=d['stats']
        for key,value in items.items():
            pairs=[];groups={'A':[],'B':[]}
            for r in d['trace' if tag=='stats' else 'raw'][2:]:
                val={}
                for k,samples in r.items():
                    if tag=='stats':
                        val[k]=median(x[0] for x in samples)
                        cols=[x[1] for x in samples]
                    else:
                        cols=[[x[key] for x in sample] for sample in samples]
                        val[k]=median(mean(x) for x in cols)
                    if k in groups:groups[k].append(list(map(median,zip(*cols))))
                pairs.append(dict(A=val['A'],B=val['B'],aa=[val['AA1'],val['AA2']]))
            assert len(pairs)==18 and value==calculate(dict(scope='cpu',margin=.05,direction='min'),pairs)
            print(key, *[[round(median(col),4) for col in zip(*g)] for g in groups.values()])
if __name__=='__main__':
    contrast()
    check_sup()
