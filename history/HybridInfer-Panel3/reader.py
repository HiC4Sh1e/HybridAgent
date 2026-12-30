from prepare import *
from dispatch import _write
import random
def pack(start,end):
    items=[]
    for n in range(start,end+1):
        k=f'r{n:03}'
        r=study/'rounds'/k
        f,b=gate.binding(r)
        # Each of the 5 designers and 3 judges is hidden independently.
        h=sealed(Path('hidden'),str(n))
        roles={'guided':'M0','plain':'P'}
        paths={roles[f['tickets'][ticket]['arm']]:r/'review'/(side+'.json') for side,ticket in b['sides'].items()}
        a=Path('extra')/k
        paths.update({v['ver']:a/x/'proposal.json' for x,v in sealed(a,'index').items()})
        paths.update({'J0':r/'review/verdict.json','J1':Path('mirror')/k/'verdict.json','J2':Path('shadow')/k/'verdict.json'})
        items.extend((n,v,p) for v,p in paths.items())
    for j in [1,2]:
        u=f'u{start}{j}'
        random.Random(1102+j).shuffle(items)
        d=Path('readers')/u
        d.mkdir(parents=True)
        shutil.copy('rubric.md',d/'read.md')
        mapping={}
        for i,(n,v,p) in enumerate(items,1):
            k=f'r{n:03}'
            x=f'X{i:02}'
            a=sealed(Path('hidden'),str(n))
            doc=read(p)
            paper={key:doc[key] for key in sorted(doc)}
            _write(d/(x+'.json'),dict(task=Path(f'inputs/{n}/task.md').read_text(encoding='utf8'),c1=a['c1'],c2=a['c2'],paper=paper))
            mapping[x]=dict(k=k,role=v,path=p.as_posix(),hash=sha(p))
        seal(Path('records'),u,dict(mapping=mapping,tree=tree(d)))
if __name__=='__main__':pack(*map(int,sys.argv[1:]))
