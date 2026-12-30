"""Fail closed before sampling. Preserve the runner and the initial two rounds byte for byte."""
from campaign import *
from run import run

def validate(n):
    key=path(n).name
    fs={}
    for (m,j),p in judges(n).items():
        v=gate.validate(read(p/'verdict.json'),read(p/'objective.json'))
        pred(v)
        values=tree(p)
        original={k:v for k,v in values.items() if k!='verdict.json'}
        if j=='J3':assert original==sealed(p.parent,m)
        assert tree(p/'rubric')==tree(REVIEWERS[j])
        fs[m+j]=values
    return fs

def dependencies():
    p=Path('../HybridInfer-Panel4')
    names=['test_prune.py','test_fanout.py','test_load.py','test_tails.py','test_plan.py']
    d=read('../../provenance/HybridInfer-Panel4.json')
    assert all(d[name]==sha(p/name) for name in names)
    return {k:d[k] for k in names}
def start(n):
    if not __debug__:raise RuntimeError('enable assertions')
    fs=validate(n)
    freeze(n)
    k=path(n).name
    assert fs==validate(n)==sealed(Path('locks'),k+'-review')['judges']
    seal(Path('locks'),k+'-guard',dict(at=time.time(),external=dependencies(),guard=sha(Path(__file__))))
    run(n)
if __name__=='__main__':start(int(sys.argv[1]))
