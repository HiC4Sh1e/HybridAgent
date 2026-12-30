"""Prepare anonymous independent reader copies after designs have arrived."""
from campaign import *
from dispatch import _write
from statistics import mean

def proposals(n):
    unit=Path('drafts')/path(n).name
    out={}
    for m in ['current','prior']:
        d=unit/m
        f=gate.check(d)
        for t,row in f['tickets'].items():
            if row['arm']=='plain' and m=='prior':continue
            key='P' if row['arm']=='plain' else 'M3' if m=='current' else 'M2'
            out[key]=d/'tickets'/t/'proposal.json'
    return out

def prepare():
    items=[(n,k,p) for n in range(1,6) for k,p in proposals(n).items()]
    for i in [1,2]:
        who='u'+str(i)
        d=Path('readers')/who;d.mkdir(parents=True)
        shutil.copyfile('rubric.md',d/'read.md')
        mapping={}
        for pos,(n,k,p) in enumerate(random.Random(4461+i).sample(items,len(items)),1):
            key=f'X{pos:02}'
            q=read(p); c=read(f'contracts/{n}.json')
            _write(d/(key+'.json'),dict(task=c['task'],c1=c['c1'],c2=c['c2'],paper={k:q[k] for k in sorted(q)}))
            mapping[key]=dict(n=n,role=k,path=p.as_posix(),hash=sha(p))
        seal(Path('locks'),who,dict(inputs=tree(d),mapping=mapping))

def grade():
    grades={}
    for who in ('u1','u2'):
        d=Path('readers')/who
        meta=sealed(Path('locks'),who)
        hashes=tree(d);hashes.pop('scores.json')
        assert hashes==meta['inputs']
        scores=read(d/'scores.json')
        assert set(scores)==set(meta['mapping'])
        for k,x in meta['mapping'].items():
            p=Path(x['path'])
            assert sha(p)==x['hash'] and read(p)==read(d/(k+'.json'))['paper']
            row=scores[k]
            assert len(row['bits'])==6 and set(row['bits'])<={0,1} and row['basis']
            grades.setdefault((x['role'],x['n']),[]).append(dict(**row,reader=who,key=k))
    out={}
    agree=0
    for k in ('P','M2','M3'):
        rows=[]
        for n in range(1,6):
            g=grades[k,n]
            a,b=(r['bits'] for r in g)
            agree+=sum(x==y for x,y in zip(a,b))
            av=list(map(mean,zip(a,b)))
            rows.append(dict(n=n,readers=g,avg=av,risk=sum(av[3:5])))
        totals=list(map(sum,zip(*(v['avg'] for v in rows))))
        print(k,totals,sum(totals),[r['risk'] for r in rows])
        out[k]=dict(rows=rows,total=totals)
    out['agreement']=agree
    print('agree',agree,'/90')
    out['per_item_agreement']=[sum(g[0]['bits'][k]==g[1]['bits'][k] for g in grades.values()) for k in range(6)]
    print('agreement by item',out['per_item_agreement'])
    _write(Path('report/grades.json'),out)

if __name__=='__main__':globals()[sys.argv[1]]()
