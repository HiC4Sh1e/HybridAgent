"""Blind reviewer-only challenge. Both versions receive the same two fixed profiles."""
import sys,json,statistics
from pathlib import Path
HOME=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HOME/'tools/pilot_scripts'))
from gate import read,need,sha,tree,sealed,validate
from dispatch import seal,_write

def evaluate():
    r=HOME/'calibration'
    f=sealed(r,'plan')
    decisions={}
    stamps={}
    for label,p in f['items'].items():
        d=r/label
        material=tree(d)
        stamps[p['version']]=material.pop('verdict.json')
        need(material==p['inputs'],'challenge changed')
        v=validate(read(d/'verdict.json'),read(d/'objective.json'))
        need(all(x['permit']!='none' for x in v['plans'].values()),'history access not approved')
        decisions[p['version']]=v
    if not (r/'predictions.json').exists():seal(r,'predictions',stamps)
    need(stamps==sealed(r,'predictions'),'prediction drift')
    target=r/'heldout.json'
    if not target.exists():
        source=HOME.parent/'work/stock-1k-26/stock-1k-summary.json'
        need(sha(source)==f['source'],'source changed')
        data=read(source)
        _write(target,{a:{str(n):data['runs'][v]['samples'][str(n)] for n in f['target']} for a,v in f['profiles'].items()})
    measured=read(target)
    for n in f['target']:
        x,y=[measured[k][str(n)] for k in 'AB']
        need(x['output_digest']==y['output_digest'],'wrong output')
        for row in [x,y]:
            need(row['eligible'] and row['min_hit_rate']>=0.95 and len(row['trials_ms'])==5
                 and abs(statistics.mean(row['trials_ms'])-row['tpot_ms'])<1e-7,'invalid trials')
    means={k:statistics.mean(x['tpot_ms'] for x in v.values()) for k,v in measured.items()}
    true=min(means,key=means.get) if max(means.values())/min(means.values())>1.01 else 'tie'
    stats={}
    for name,v in decisions.items():
        ranges={s:v['plans'][s]['range'] for s in 'AB'}
        stats[name]=dict(preferred=v['decision'],prob=v['probabilities'][true],
          brier=sum((x-(k==true))**2 for k,x in v['probabilities'].items()),ranges=ranges,
          covered=sum(pair[0]<=means[k]<=pair[1] for k,pair in ranges.items() if pair),
          mean_width=statistics.mean(x[1]-x[0] for x in ranges.values() if x))
    return dict(means=means,winner=true,results=stats,heldout=sha(target))
if __name__=='__main__':
    r=HOME/'calibration'
    actual=evaluate()
    if not (r/'result.json').exists():seal(r,'result',actual)
    need(actual==sealed(r,'result'),'calibration changed')
    print(actual)
