from summarize import *
def calculate_grades():
    rows=[['task','version','reader','key','bits','total','basis','error']]
    allscores={}
    for f in sorted(Path('locks').glob('u??.json')):
        d=Path('readers')/f.stem
        doc=sealed(f.parent,f.stem)
        raw=tree(d);raw.pop('scores.json')
        assert raw==doc['files']
        grades=read(d/'scores.json')
        assert grades.keys()==doc['mapping'].keys()
        for idx,t in doc['mapping'].items():
            path_=Path(t['path'])
            assert sha(path_)==t['sha'] and read(path_)==read(d/(idx+'.json'))['paper']
            role=t['role'];n=t['n']
            q=grades[idx];bits=q['bits']
            assert len(bits)==(3 if role.startswith('J') else 6) and set(bits)<={0,1}
            rows.append([n,role,f.stem,idx,''.join(map(str,bits)),sum(bits),q['basis'],q['error']])
            allscores.setdefault((role,n),[]).append(bits)
    table("grades",rows)
    assert len(allscores)==35 and all(len(x)==2 for x in allscores.values())
    out={}
    for role in ['P','M0','M1','M2','J0','J2','J3']:
        items=[list(map(mean,zip(*allscores[role,n]))) for n in range(1,6)]
        sums=list(map(sum,zip(*items)))
        out[role]=dict(bits=sums,scores=items,total=sum(sums))
        print(role,sums,sum(sums))
    for j in [False,True]:
        bits=[(a,b) for (role,n),pairs in allscores.items() if role.startswith('J')==j for a,b in zip(*pairs)]
        print('agree',j,sum(a==b for a,b in bits),len(bits))
    from dispatch import _write
    _write(report/'grades.json',out)
if __name__=='__main__':calculate_grades()
