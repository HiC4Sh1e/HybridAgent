"""Offline CPU runner. Only uses policies checked and approved in both arms."""
from campaign import *
from dispatch import _write, _digest
from measure import begin, result
from raw_pairs import export as rebuild
from statistics import median
import anchors, gc, traceback, zipfile

def versions(n):
    paths=locations(n)
    label={'current':'M3','prior':'M2'}
    policies={'X':dict(regular='X',exception='X'),'Y':dict(regular='Y',exception='Y')}
    sides={}
    for m,r in paths.items():
        f,b,v,a=gate.approved(r)
        assert all(v['plans'][k]['permit']!='none' for k in 'AB') and pred(v)[4]==[1]
        sides[m]={}
        for k,t in b['sides'].items():
            role='P' if f['tickets'][t]['arm']=='plain' else label[m]
            pol=read(r/'review'/(k+'.json'))['policy']
            assert policies.setdefault(role,pol)==pol
            sides[m][k]=role
    return policies,sides

def samples(log,m):
    rows=[]
    for obs in log['raw']:
        if obs['pair']<=0:continue
        for k,role in {**log['sides'][m],'AA1':'AA1','AA2':'AA2'}.items():
            pair=str(obs['pair'])
            value=median(.7*n+.3*f for n,f in obs['times'][role])
            rows.append(dict(pair=pair,id=pair+'-'+k,label=k,value=value,workload=log['workload']))
    return rows

def run(n):
    if not __debug__:raise RuntimeError('assertions required')
    key=path(n).name
    lock=sealed(Path('locks'),key+'-review')
    assert lock['at']<time.time()
    pp,sides=versions(n)
    archive=Path('versions')/(key+'.zip')
    with zipfile.ZipFile(archive) as z:
        version=z.comment.decode()
        z.extractall(Path('versions')/key)
    sys.path.insert(0,str(Path('versions')/key))
    import torch,validate
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    assert Path(validate.cache.__file__).resolve().is_relative_to((Path('versions')/key).resolve())
    c=read(f'contracts/{n}.json')
    check_fn,measure=getattr(validate,c['name'])()
    routes={k:validate.Routes(**v) for k,v in pp.items()}
    log=dict(n=n,workload=_digest(sealed(Path('locks'),key)),policies=pp,sides=sides,
             version=version,archive=sha(archive),raw=[],started=time.time(),
             scripts={s:sha(Path(s)) for s in ['campaign.py','anchors.py','validate.py','run.py']})
    for m,r in locations(n).items():
        for s in 'AB':
            _write(r/'implementation'/s/'route.json',dict(policy=pp[sides[m][s]],archive=log['archive']))
        begin(r)
    verified={}
    for k,route in routes.items():
        verified[k]=check_fn(route)
    log['correctness']=verified
    log['probes']=validate.probes(n,measure,routes)
    log['ready']=time.time()
    gc.collect()
    gc.disable()
    try:
        for p in range(-1,25):
            pair=['X','Y','P','M2','M3']
            if p%2==0:pair.reverse()
            aa='X' if (p-1)%4<2 else 'Y'
            order=['AA1',*pair,'AA2']
            obs=dict(pair=p,aa=aa,order=order,times={},anchor=anchors.sample(n))
            obs['calibrated_at']=time.time()
            for k in order:
                r=routes[aa if k in ('AA1','AA2') else k]
                obs['times'][k]=[[measure(r,0),measure(r,1)] for _ in range(3)]
            obs['done']=time.time()
            log['raw'].append(obs)
    finally:gc.enable()
    log['finished']=time.time()
    for m,r in reversed(list(locations(n).items())):
        e=r/'evidence'
        _write(e/'source-log.json',log)
        outcomes={s:dict(status='ok',reason=json.dumps(verified[role])) for s,role in sides[m].items()}
        _write(e/'runner.json',dict(receipt_sha256=sha(e/'receipt.json'),outcomes=outcomes,samples=samples(log,m),sources={'source-log.json':sha(e/'source-log.json')}))
        rebuild(r)
        z=result(r);seal(r,'result',z)
        print(n,m,z['outcome'],z['stats']['values'],z['stats']['ci'])
    for k in routes:
        print(k,[round(median(median(t[f] for t in obs['times'][k]) for obs in log['raw'][2:]),3) for f in [0,1]])
if __name__=='__main__':run(int(sys.argv[1]))
