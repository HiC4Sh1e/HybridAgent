"""Recalculate the post hoc anchor comparison and all three paired bootstrap intervals."""
from pathlib import Path
import hashlib,json,math
from statistics import median,mean
from ablate_branch import summarize, ROOT
def read(name):
    return json.loads((ROOT/'report'/name).read_text(encoding='utf8'))
def compute():
    log=read('ablation.json')
    for f,sha in log['meta']['sha256'].items():
        assert hashlib.sha256((ROOT/f).read_bytes()).hexdigest()==sha
    for i,names in enumerate([['on','off'],['on','off','anchor'],['on','off','baseline']],1):
        q=log[f'r{i:03}']
        result=summarize(q['raw'],names,q['seed'])
        for k,v in result.items():
            assert q[k]==v,k
        print(i, {k:[round(x,2) for x in v] for k,v in q['bins'].items()})
    probe=read('probe.json')
    old=490.4908
    rem=old-probe['prior_us']
    rows=[]
    for r in log['r002']['raw']:
        if r['phase']=='formal':
            ref=median(x[0] for x in r['on'])
            pred=[old,rem+probe['weighted_us'],rem+median(x[0] for x in r['anchor'])]
            rows.append(dict(pair=r['pair'],anchor_first=r['order'][0]=='anchor',actual=ref,estimated=pred,ape=[100*abs(x-ref)/ref for x in pred]))
    data=dict(order=['J3','isolated','coincident'],observations=rows,
              mdape=list(map(median,zip(*(r['ape'] for r in rows)))),
              mape=list(map(mean,zip(*(r['ape'] for r in rows)))))
    data['before']=[median(x) for x in zip(*(r['ape'] for r in rows if r['anchor_first']))]
    data['after']=[median(x) for x in zip(*(r['ape'] for r in rows if not r['anchor_first']))]
    data['lagged']=median(100*abs(y['actual']-x['estimated'][2])/y['actual'] for x,y in zip(rows,rows[1:]))
    print('Pre / post / lagged',data['before'],data['after'],data['lagged'])
    print('MdAPE',data['mdape'],'MAPE',data['mape'])
    (ROOT/'report/anchor.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf8',newline='\n')
if __name__=='__main__':compute()
