"""Supplemental service comparison. Frozen original vs integrated checkout, 12 paired traces."""
from prepare import *
from dispatch import _write
import importlib.util,runpy,statistics
from measure import calculate
import torch
def load_package(location,name):
    spec=importlib.util.spec_from_file_location(name,location/'hybridinfer/__init__.py')
    api=importlib.util.module_from_spec(spec)
    sys.modules[name]=api
    spec.loader.exec_module(api)
    assert sys.modules[name+'.core.engine'].__file__==str((location/'hybridinfer/core/engine.py').resolve())
    return api
def summarize(rows):
    result={}
    for metric in ['ttft_ms','tpot_ms','gap_p50_ms','gap_p90_ms','gap_p99_ms','max_gap_ms','elapsed_ms','throughput']:
        pairs=[]
        for i in range(1,13):
            group={x['label']:x[metric] for x in rows if x['pair']==i}
            pairs.append(dict(A=group['branch'],B=group['original'],aa=[group['first'],group['last']]))
        result[metric]=calculate(dict(scope='cpu',margin=.05,direction='max' if metric=='throughput' else 'min'),pairs)
    return result
if __name__=='__main__':
    location=Path(sys.argv[1]).resolve()
    original=load_package(root/'source','start_cpu')
    branch=load_package(location,'hybridinfer')
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    ops=runpy.run_path(str(location/'benchmarks/cpu_serving_contract.py'))
    source=ops['prepare'](1024)
    rows=[]
    for i in range(13):
        order=['branch','original'] if i%2==0 else ['original','branch']
        twin='original' if i%4<2 else 'branch'
        for label in ['first',*order,'last']:
            chosen=twin if label in ('first','last') else label
            result=ops['run_trace'](original if chosen=='original' else branch,*source,1024)
            rows.append(dict(pair=i,label=label,checkout=chosen,**result))
        print(i,flush=True)
    assert len({x['digest'] for x in rows})==1
    report=summarize(rows)
    _write(Path('records/service.json'),dict(stats=report,rows=rows))
    print(report)
