"""Check ledger arithmetic, invalid inputs, thresholds on both sides, and all sealed point forecasts."""
from pathlib import Path
import copy, json, math, sys
from campaign import judges, path, read, predictions
tool=Path("next/ascend-design-review/scripts")
sys.path.insert(0,str(tool.resolve()))
from cost import check
data=read(tool/'example.json')
result=check(data)
assert math.isclose(result['total_us']['A'],3)
assert math.isclose(result['total_us']['B'],3.15)
for name, value in [('weights',[1,1,1,1]),('margin',0),('margin',True),('margin',float('nan')),
                    ('claimed_us',{'A':4,'B':3.15}),('terms',data['terms']*2)]:
    try:check({**data,name:value})
    except ValueError:pass
    else:raise AssertionError('accepted '+name)
for field,bad in [('unit',''),('counts',[1,2,3,-4]),('ns',[True]*4),('source','')]:
    x=copy.deepcopy(data)
    x['terms'][0][field]=bad
    try:check(x)
    except ValueError:pass
    else:raise AssertionError('accepted '+field)
def review():
    records=[]
    boundaries={}
    for i in range(1,6):
        for version,folder in judges(path(i)).items():
            p=predictions(read(folder/'verdict.json'))
            doc=dict(weights=data['weights'],margin=.05,claimed_us=dict(zip('AB',p[2])),
                     terms=[dict(name=k,side=k,counts=[1]*4,unit='call',ns=[x*1000 for x in v],
                                 source='sealed bins') for k,v in zip('AB',p)])
            try:result=check(doc)
            except ValueError as e:
                records.append((i,version,str(e)))
                continue
            if version=='J3':
                boundaries[i]=result
            for k,other in (('A','B'),('B','A')):
                for t,w in zip(result['one_bin_threshold'][k],data['weights']):
                    y=result['total_us'][other]
                    x=result['total_us'][k]-w*t['net_cut_us']
                    for s in [1,-1]:
                        assert (2*(y-x+s*1e-5)/(x+y-s*1e-5)>.05)==(s>0)
    example=boundaries[3]['total_us']
    pct=lambda u:200*(example['B']+21.7*u-example['A'])/(example['B']+21.7*u+example['A'])
    limit=example['A']*2.05/1.95
    assert pct(.34)<5<pct(.36)
    assert abs((limit-example['B'])/21.7 - boundaries[3]['adverse_bin_us']['B'][3]*.4/21.7)<1e-10
    print('R3',pct(.34),pct(.36),'B us/slot',(limit-example['B'])/21.7)
    print('R4',boundaries[4]['adverse_bin_us']['B'][-1])
    assert not records
    print('10 malformed ledgers rejected. 15 sealed pairs replayed. Issues:',records)
if __name__=='__main__':review()
