"""Reconstruct all issue materials and measurement receipts without executing prototypes."""
from campaign import *
import zipfile,tempfile,statistics
from measure import verify
from readers import proposals
from run import versions,samples

def verify_round(n):
    key=path(n).name
    from guard import validate,dependencies
    initial=sealed(Path('locks'),key)
    lock=sealed(Path('locks'),key+'-review')
    cfg=read(f'contracts/{n}.json')
    inputs=Path('inputs')/key
    assert initial['inputs']==tree(inputs)
    assert initial['anchor']==sha(Path('anchors.py')) and initial['plan']==sha(Path('plan.md'))
    assert initial['contract']==sha(Path(f'contracts/{n}.json')) and initial['source']==sha(Path('source.zip'))
    assert read(inputs/'price.json')==read('prices.json')[str(n)]
    assert sha(inputs/cfg['file'])==sha(Path('source/hybridinfer/core')/cfg['file'])
    assert read(inputs/'price.json')['base_us']==[statistics.median(a) for a in read(inputs/'price.json')['samples_us']]
    pp,sides=versions(n)
    drafted=proposals(n)
    log=read(path(n)/'evidence/source-log.json')
    assert pp==log['policies'] and sides==log['sides']
    assert initial['at']<=lock['at']<=log['started']<=log['ready']
    assert all(sha(Path(f))==h for f,h in log['scripts'].items())
    with zipfile.ZipFile(Path('versions')/(key+'.zip')) as z:
        assert z.comment.decode()==log['version'] and z.testzip() is None
        assert sha(Path(z.filename))==log['archive']
        assert {k for k in z.namelist() if not k.endswith('/')}==set(tree(Path('versions')/key))
        assert all(z.read(k)==(Path('versions')/key/k).read_bytes() for k in z.namelist() if not k.endswith('/'))
    assert len(log['raw'])==26
    assert validate(n)==lock['judges']
    deps=dependencies()
    if n>=3:
        guard=sealed(Path('locks'),key+'-guard')
        assert guard['external']==deps and guard['guard']==sha(Path('guard.py'))
        assert lock['at']<=guard['at']<=log['started']
    counts=log['probes']['counts']
    assert counts['X']+counts['Y']==[[0,0,1,1],[2,16,2,2],[2,24,2,9],[8188,8187,0,0],[0,3071,0,8]][n-1]
    for k in pp:
        assert counts[k]==[counts[pp[k]['regular']][0],counts[pp[k]['exception']][1]]
    ts=log['ready']
    for p,row in enumerate(log['raw'],-1):
        assert row['pair']==p and ts<=row['calibrated_at']<=row['done']
        ts=row['done']
        assert len(row['anchor'])==2 and all(len(a)==3 and min(a)>0 for a in row['anchor'])
        assert set(row['times'])==set(row['order'])==set(pp)|{'AA1','AA2'}
        expected=['X','Y','P','M2','M3']
        assert row['order']==['AA1',*(expected if p%2 else expected[::-1]),'AA2']
        assert row['aa']==('X' if (p-1)%4<2 else 'Y')
        for xs in row['times'].values():assert len(xs)==3 and all(len(x)==2 and min(x)>0 for x in xs)
    assert ts<=log['finished']
    for m,r in locations(n).items():
        with tempfile.TemporaryDirectory() as temp:
            target=Path(temp)/'t'
            export(target,method='baseline',reviewer='J4',signals=[cfg['signal']],refined=m=='prior',challenge=m=='current')
            assert tree(target)==tree(Path('packs')/key/m)==initial['pack'][m]
        result=verify(r)
        f,b,v,a=gate.approved(r)
        assert f['at']<=b['at']<=a['at']<=lock['at']
        assert f['public']==initial['inputs']
        orig=gate.check(Path('drafts')/key/m)
        assert orig['public']==f['public'] and orig['guided']==f['guided']
        for s,t in b['sides'].items():
            assert sha(drafted[sides[m][s]])==sha(r/'tickets'/t/'proposal.json')
            assert read(drafted[sides[m][s]])==read(r/'review'/(s+'.json'))
            assert read(r/'implementation'/s/'route.json')==dict(policy=pp[sides[m][s]],archive=log['archive'])
        assert log==read(r/'evidence/source-log.json')
        assert samples(log,m)==read(r/'evidence/runner.json')['samples']
        for j in ['J3','J4']:
            q=judges(n)[m,j]
            assert tree(q)==lock['judges'][m+j]
            assert tree(q/'rubric')==tree(REVIEWERS[j])
            for fn in [*initial['inputs'],'A.json','B.json']:
                assert sha(q/fn)==sha(r/'review'/fn)
            vote=gate.validate(read(q/'verdict.json'),f['config'])
            pred(vote)
            if pp[sides[m]['A']]==pp[sides[m]['B']]:assert vote['decision']=='tie'
    assert read(path(n)/'board/shared_board.json')['stage']=='finished'
    print(key,log['version'][:7],log['probes']['counts']['X'],log['probes']['counts']['Y'])

def supplements():
    from calibration_stats import paired
    from statistics import median
    extra=read('report/stress.json')
    matched=read('report/matched.json')
    assert [x['n'] for x in extra]==list(range(1,6))
    assert set(matched)=={'first','last','distinct'}
    for item in extra+list(matched.values()):
        assert len(item['raw'])==26
        values={k:[median(row[k]) for row in item['raw'][2:]] for k in item['raw'][0]}
        aa=0
        if 'left' in values:
            aa=sorted(2*abs(x-y)/(x+y) for x,y in zip(values['left'],values['right']))[21]
            assert item['aa']==aa
        assert paired(values['X'],values['Y'],noise=aa)==item['stats']
        assert median(values['adaptive'])==item['adaptive']


if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    with zipfile.ZipFile('source.zip') as z:
        assert z.comment.decode()=='3be08b820a663cdb641d7dd79938fdbf65d4955a'
        assert {f for f in z.namelist() if not f.endswith('/')}==set(tree(Path('source')))
        assert all(z.read(f)==(Path('source')/f).read_bytes() for f in z.namelist() if not f.endswith('/'))
    original=json.loads(Path("format/r004-prior-J3.original.txt").read_text(encoding='utf8'),strict=False)
    assert original==read(judges(4)['prior','J3']/"verdict.json")
    for i in range(1,(int(sys.argv[1]) if len(sys.argv)>1 else 5)+1):verify_round(i)
    supplements()
