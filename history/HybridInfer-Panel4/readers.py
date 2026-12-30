from campaign import *
from dispatch import _write
def papers(n):
    r=path(n)
    f,b=gate.binding(r)
    role={'guided':'M2','plain':'P'}
    paths={role[f['tickets'][key]['arm']]:r/'review'/(side+'.json') for side,key in b['sides'].items()}
    paths.update({j:p/'verdict.json' for j,p in judges(r).items()})
    for k,v in sealed(Path('locks'),r.name)['extra'].items():
        p=Path('extra')/r.name/k
        contents=tree(p)
        contents.pop('proposal.json')
        assert contents==v['inputs']
        gate.proposal(p/'proposal.json',f['config'])
        paths[v['role']]=p/'proposal.json'
    return paths
def makebatch(first,last):
    items=[(n,key,p) for n in range(first,last+1) for key,p in papers(n).items()]
    for a in [1,2]:
        uid=f'u{first}{a}'
        d=Path('readers')/uid
        d.mkdir(parents=True)
        shutil.copy('rubric.md',d/'read.md')
        order=random.Random(444*first+a).sample(items,len(items))
        mapping={}
        for i,(n,role,p) in enumerate(order,1):
            x=f'X{i:02}'
            t=read(f'contracts/{n}.json')
            q=read(p)
            _write(d/(x+'.json'),dict(task=t['task'],c1=t['c1'],c2=t['c2'],paper={k:q[k] for k in sorted(q)}))
            mapping[x]=dict(role=role,n=n,path=p.as_posix(),sha=sha(p))
        seal(Path('locks'),uid,dict(files=tree(d),mapping=mapping))
        print(uid,len(mapping))
if __name__=='__main__':makebatch(*map(int,sys.argv[1:]))
