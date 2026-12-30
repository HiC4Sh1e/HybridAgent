"""Post-hoc single factor replay of the R4 primary on its original workload."""
from prepare import *
from dispatch import _write
from measure import calculate
import statistics
sys.path.insert(0,str(root/'source'))
from test_metrics import make
p=Path('study/rounds/r004/implementation/A/candidate.py')
s=p.read_text(encoding='utf8')
fast=s[:s.index('    if (length >=')]+s[s.index('    positive.sort()'):]
cases={}
check,measure=make()
for key,code in [('A',s),('B',fast)]:
    env={}
    exec(compile(code,'approved_'+key,'exec'),env)
    cases[key]=env['delivery_stats']
    check(cases[key])
samples=[];pairs=[]
for i in range(-1,19):
    trace={}
    for k in ['AA1',*('AB' if i%2 else 'BA'),'AA2']:
        fn=cases[('A' if i%4<2 else 'B') if k.startswith('AA') else k]
        trace[k]=[measure(fn,i) for _ in range(3)]
    samples.append(trace)
    data={k:statistics.median(x[0] for x in v) for k,v in trace.items()}
    if i>0:pairs.append(dict(A=data['A'],B=data['B'],aa=[data['AA1'],data['AA2']]))
report=calculate(dict(scope='cpu',margin=.05,direction='min'),pairs)
print(report)
_write(Path('records/stats_ablation.json'),dict(stats=report,trace=samples,approved=sha(p),variant=fast))
