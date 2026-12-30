from summarize import *
from measure import calculate
import itertools
lock=sealed(Path('records'),'sensitivity')
assert sha(Path('stability.py'))==lock['script']
for n in lock['scope']:
    raw=read(f'records/stability{n}.json')
    assert raw['start']>=lock['at'] and len(raw['raw'])==80
    pairs=[]
    for i in range(1,19):
        vals={s['label']:median(s['times']) for s in raw['raw'] if s['pair']==i and len(s['times'])==5}
        pairs.append(dict(A=vals['A'],B=vals['B'],aa=[vals['AA1'],vals['AA2']]))
    assert pairs==raw['pairs'] and calculate(read(f'inputs/{n}/objective.json'),pairs)==raw['stats']
    print(n,raw['stats']['winner'])
for k,q in read('records/frequency.json').items():
    x=q['formal']
    assert len(x)==12 and q['medians']=={i:median(t[i] for t in x) for i in 'AB'}
    print(k,round(median(100*(1-t['B']/t['A']) for t in x),2))
assert read('records/contacts.json')['full_checks']==2400
assert [x['accepted_old_state'] for x in read('records/rotation.json')]==[False,False,True,False]
assert [x['accepted'] for x in read('records/types.json').values()]==[False,True]
for k in [1,2,3]:
    extra=read(f'records/extra{k}.json')
    assert extra['A']==extra['B']
w=read('records/weighting.json')
weights=[0]*8
for top in itertools.combinations(range(8),2):
    other=sorted(set(range(8))-set(top))
    for j,i in enumerate(sorted(list(top)+other[:3])+other[3:]):weights[i]+=8-j
assert weights==w['weights']
from zipfile import ZipFile
with ZipFile('source.zip') as z:
    for f in z.namelist():
        if not f.endswith('/'):assert z.read(f)==(Path('source')/f).read_bytes()
print('evidence consistent')
