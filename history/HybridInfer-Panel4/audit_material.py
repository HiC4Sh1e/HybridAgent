"""Rebuild the three method variants, including only the predeclared trigger."""
from campaign import *
import tempfile
def check_material(n):
    k=path(n).name
    meta=sealed(Path('locks'),k)
    cfg=read(f'contracts/{n}.json')
    d=Path('inputs')/k
    assert tree(d)==meta['inputs']
    assert sha(d/'cost.json')==sha(Path('public_cost.json'))
    assert all(sha(d/name)==sha(Path('source/hybridinfer/core')/name) for name in cfg['files'])
    with tempfile.TemporaryDirectory() as td:
        for role in ['M0','M1','M2']:
            t=Path(td)/role
            export(t,signals=([cfg['signal']] if role!='M0' else []),reviewer='J3',refined=role=='M2')
            if role=='M2':assert tree(t)==tree(Path('packs')/k)==meta['pack']
            else:
                key=next(key for key,v in meta['extra'].items() if v['role']==role)
                package=Path('extra')/k/key
                assert tree(t/'ascend-serving-eval')==tree(package/'guide')
                assert all(sha(package/f)==v for f,v in meta['inputs'].items())
                assert sha(package/'instructions.md')==sha(lab.parent/'references/expert.md')
                current=tree(package);current.pop('proposal.json')
                assert current==meta['extra'][key]['inputs']
                gate.proposal(package/'proposal.json',read(d/'objective.json'))
if __name__=='__main__':
    for n in range(1,6):check_material(n)
    print('All 15 guide versions reconstructed successfully')
