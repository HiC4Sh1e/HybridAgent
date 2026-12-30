"""Validate each sealed round and reconstruct the exported comparison tables."""
from pathlib import Path
import sys,csv,statistics as st,json,io
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE/'skills/ascend-bench-rsi/scripts'))
from panel import status
from dispatch import read,need,sha,tree,_digest,_write
from gate import validate,approved
from measure import verify
def write(name,vals):
    p=BASE/'report'/name
    p.parent.mkdir(exist_ok=True)
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f).writerows(vals)
def main():
    campaign=status(BASE/'study')
    process=read(BASE/'process.json')
    summaries=[['轮次','主指标','单位','原版','高级专家','普通专家','高级相对普通差异%','区间下界%','区间上界%','优选','实测','高级设计分','普通设计分','Brier','配对数','CPU测试秒']]
    individual=[['轮次','阶段','标签','实际执行','配对号','主指标','分项或核验值']]
    requests=[['阶段','标签','实际执行','配对','请求','输入','命中率','输出','入队tick','首次交付tick','TTFT_ms','TPOT_ms','ITL_ms','P50','P95','P99','最长间隔_ms']]
    roles=[['轮次','角色','编号','G1','G2','G3','G4','解释']]
    rows=[]
    for i,item in enumerate(campaign['history'],1):
        name=f'r{i:03d}'
        d=BASE/'study/rounds'/name
        f,b,v,a=approved(d)
        need(f['at']<=b['at']<=a['at'],'bad sequence')
        z=verify(d)
        who={k:f['tickets'][t]['arm'] for k,t in b['sides'].items()}
        inverse={arm:k for k,arm in who.items()}
        g=inverse['guided'];p=inverse['plain']
        evidence=d/'evidence'
        raw=read(evidence/'source-timings.json')
        need(raw['started']>=a['at'] and raw['source']==sha(BASE/'source.zip'),'untrusted run')
        for path,h in raw['scripts'].items():need(sha(BASE/path)==h or (path!=f['config']['family']+'bench.py' and (BASE/'archived'/path).exists() and sha(BASE/'archived'/path)==h),'runner drift '+path)
        runner=read(evidence/'runner.json')
        samples=[]
        for row in raw['observations']:
            k=who.get(row['side'],row['side'])
            label=row.get('label',row['side'])
            individual.append([name,row['phase'],label,k,row.get('pair'),row['value'],json.dumps(row['detail'],ensure_ascii=False)])
            if row['phase']=='measure' and label!='base':
                samples.append({key:row[key] for key in ('id','pair','label','workload','value')})
            for x in row['detail'].get('requests',[]):
                requests.append([row['phase'],label,k,row.get('pair')]+[x[var] for var in ['request_id','input_tokens','prefix_hit_rate','output_tokens','submit_tick','first_tick','ttft_ms','tpot_ms','itl_ms','itl_p50_ms','itl_p95_ms','itl_p99_ms','max_gap_ms']])
        need(samples==runner['samples'] and raw['outcomes']==runner['outcomes'],'raw samples changed')
        med={k:st.median(t['value'] for t in raw['observations'] if t.get('label')==k) for k in ('base','A','B')} if samples else {}
        stats=z['stats']
        bounds=None
        if stats:
            bounds=[100*x for x in stats['ci']] if g=='A' else [-100*x for x in reversed(stats['ci'])]
            diff=200*(med[p]-med[g])/(med[g]+med[p])
        else:diff=None
        for key in 'AB':roles.append([name,who[key],key,*process[name][key],process[name]['basis']])
        result=dict(round=name,guided=g,plain=p,preferred=z['preferred'],measured=z['measured'],medians=med,
                gscore=sum(process[name][g]),pscore=sum(process[name][p]),diff=diff,bounds=bounds,
                probabilities=v['probabilities'],brier=z['brier'],noise=stats and stats['noise'],
                unit=f['config']['unit'],n=stats and stats['n'],seconds=raw['finished']-raw['started'])
        alt=BASE/'shadow'/name
        if alt.exists():
            t=tree(alt);t.pop('verdict.json')
            need(t==read(alt.with_suffix('.json')),'review changed')
            need(all(sha(alt/k)==sha(d/'review'/k) for k in t if not k.startswith('rubric/')),'shadow input mismatch')
            v0=validate(read(alt/'verdict.json'),f['config'])
            result['old']=dict(decision=v0['decision'],probabilities=v0['probabilities'],
                brier=sum((prob-(z['outcome']==k))**2 for k,prob in v0['probabilities'].items()) if z['brier'] is not None else None)
        rows.append(result)
        summaries.append([name,f['config']['metric'],result['unit'],med.get('base'),med.get(g),med.get(p),diff,*(bounds or [None,None]),z['preferred'],z['measured'],result['gscore'],result['pscore'],result['brier'],result['n'],result['seconds']])
    write('scores.csv',summaries);write('observations.csv',individual);write('requests.csv',requests);write('design.csv',roles)
    _write(BASE/'report/results.json',dict(campaign=campaign,rounds=rows))
    print('validated',campaign['rounds'],campaign['state'],'observations',len(individual)-1,'requests',len(requests)-1)
if __name__=='__main__':main()
