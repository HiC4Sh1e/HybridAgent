"""Exploratory post-study audit of implied switch boundaries and deployed cost."""
from campaign import *
from statistics import median
from score import err, mix, save
import csv
sys.path.insert(0,str(root/'next/ascend-design-review/scripts'))
from window import forecast


def limit(x,xf,y,yf):
    return (mix(x,xf)*41/39-.7*y)/.3


def compare():
    original = list(csv.DictReader(Path('report/forecasts.csv').open(encoding='utf-8-sig')))
    results = read('report/results.json')['trials']
    rows = []
    for n in range(1,6):
        data = results[str(n)]
        anchors = [x['anchor'] for x in read(path(n)/'evidence/source-log.json')['raw'][2:]]
        actual = [data[c][k] for k in ('x','y') for c in 'NF']
        for (m,j),p in judges(n).items():
            q,w,claimed,_,_ = pred(read(p/'verdict.json'))
            runs = forecast(dict(points=q,share=w,base=read(p/'price.json')['base_us'],
                                 anchors=anchors,forced=.3,margin=.05))
            pair = 'M3' if m=='current' else 'M2'
            for name,r in runs.items():
                pts = r['points']
                assert pts == [float(o['estimate']) for o in original
                               if (o['task'],o['pair'],o['judge'],o['method'])==(str(n),pair,j,name)]
                assert abs(limit(*pts)-r['limit_us']) < 1e-6
                # Posterior analysis only. Reconstruct same routing plus submitted fixed overhead.
                tr = data['outcomes'][m]
                assert all(data['policy'][side] == dict(regular='X',exception='Y')
                           for side in tr['sides'].values())
                a,b = [mix(pts[0],pts[3]) + v - mix(q[0],q[3]) for v in claimed]
                rows.append(dict(task=n,judge=j,pair=pair,method=name,
                    limit_us=r['limit_us'],actual_limit_us=limit(*actual),
                    limit_ape=err(r['limit_us'],limit(*actual)),
                    deployed_A_ape=err(a,tr['stats']['values']['A']),
                    deployed_B_ape=err(b,tr['stats']['values']['B'])))
    assert len(rows)==80
    save('transfer',rows)
    for j in ['J3','J4']:
        for name in ('static','live','unit','lag'):
            part = [x for x in rows if x['judge']==j and x['method']==name]
            print(j,name,round(median(x['limit_ape'] for x in part),2),
                  round(median(x['deployed_'+s+'_ape'] for x in part for s in 'AB'),2))


def tests():
    v = dict(points=[2,4,10,1],share=[1,0,1,1],base=[1,1],forced=.3,margin=.05,
             anchors=[[[10]*3,[.01]*3],[[1]*3,[1]*3]])
    o = forecast(v)
    assert o['live']['series'][0] == [5,4,25,.4]
    assert o['lag']['series'][1]==o['live']['series'][0]
    assert not o['static']['reachable']
    for key,value in [('forced',1),('share',[1]*3+[True]),('margin',0),('actual',1),
                      ('anchors',[]),('points',[1,2,3,float('nan')]),('base',[0,1])]:
        try:forecast({**v,key:value})
        except ValueError:continue
        raise AssertionError(key)


if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    tests()
    compare()
