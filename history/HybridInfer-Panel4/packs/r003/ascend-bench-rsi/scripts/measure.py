"""Compute reviewer calibration on approved material, preserving preference separately."""
import statistics as st, random,sys
from gate import approved,need,read,tree,sha,positive,words,exact,seal,sealed,Path
from dispatch import _digest

def calculate(cfg,rows):
    # Each repetition retains both arms, same workload and independent A/A when available.
    estimate=st.mean if cfg['scope']=='history' else st.median
    a,b=([x[k] for x in rows] for k in 'AB')
    sign=1 if cfg['direction']=='min' else -1
    def diff(x,y):return sign*2*(y-x)/(x+y)
    count=len(rows)
    aa=[abs(diff(*i['aa'])) for i in rows if i['aa'] is not None]
    noise=sorted(aa)[int(.95*(len(aa)-1))] if aa else None
    band=max(cfg['margin'],noise or 0)
    rng=random.Random(4025)
    boot=[]
    for _ in range(3000):
        sample=rng.choices(range(count),k=count)
        boot.append(diff(estimate(a[i] for i in sample),estimate(b[i] for i in sample)))
    boot.sort()
    lo,hi=boot[74],boot[2924]
    screen='A' if lo>band else 'B' if hi< -band else 'tie' if lo>=-band and hi<=band else 'uncertain'
    # A/A is a veto on directional wins, never evidence of equivalence.
    winner='uncertain' if screen=='tie' and (lo < -cfg['margin'] or hi > cfg['margin']) else screen
    return dict(winner=winner,noise_screen=screen,ci=[lo,hi],margin=band,noise=noise,values=dict(A=estimate(a),B=estimate(b)),n=count)

def score(cfg,v,m):
    exact(m,'scope contract_hash artifact outcomes rows')
    need(m['scope']==cfg['scope'] and m['contract_hash']==_digest(cfg) and words(m['artifact']),'wrong scope or contract')
    allowed={s for s in 'AB' if v['plans'][s]['permit']!='none'}
    need(set(m['outcomes'])==allowed,'not authorized or missing measurement status')
    for x in m['outcomes'].values():
        exact(x,'status reason')
        need(x['status'] in ('ok','incorrect','blocked') and words(x['reason']),'outcome status')
    rows=m['rows']
    need(type(rows)==list,'rows')
    ids=set()
    for row in rows:
        exact(row,'id workload A B aa')
        need(words(row['id']) and row['id'] not in ids and words(row['workload']),'duplicate or missing pair')
        ids.add(row['id'])
        need(all(positive(row[s]) for s in 'AB'),'positive measurements required')
        aa=row['aa']
        need((aa is None and cfg['scope']=='history') or
             (type(aa)==list and len(aa)==2 and all(positive(a) for a in aa)),'missing A/A or invalid measurements')
    out=dict(outcome='unobserved',stats=None,brier=None,correct_choice=None,regret=None,coverage={})
    statuses={s:x['status'] for s,x in m['outcomes'].items()}
    if len(allowed)<2 or 'blocked' in statuses.values():
        need(not rows,'no complete pairing');return out
    if 'incorrect' in statuses.values():
        need(not rows,'invalid timing after failure')
        good=[s for s in statuses if statuses[s]=='ok']
        out['outcome']=good[0] if good else 'both_invalid'
    else:
        need(len(rows)>=cfg['min_pairs'],'incomplete experiment')
        stats=calculate(cfg,rows)
        win=stats['winner']
        out.update(stats=stats,outcome=win)
        for label,value in stats['values'].items():
            expected=v['plans'][label]['range']
            if expected is not None:out['coverage'][label]=expected[0]<=value<=expected[1]
        if v['decision'] in ('A','B'):
            chosen=stats['values'][v['decision']]
            best=(min if cfg['direction']=='min' else max)(stats['values'].values())
            out['regret']=abs(chosen-best)/best
    if out['outcome'] in ('A','B','tie'):
        out['brier']=sum((p-(out['outcome']==k))**2 for k,p in v['probabilities'].items())
        out['correct_choice']=out['outcome']==v['decision']
    return out

def result(r):
    f,b,v,auth=approved(r)
    cfg=f['config']
    root=r/'evidence'
    m=read(root/'measurement.json')
    from raw_pairs import reconstruct
    need(m==reconstruct(r),'submitted values do not match runner evidence')
    artifacts=tree(root)
    need(m['artifact'] in artifacts and m['artifact']!='measurement.json','missing raw evidence')
    need(read(root/'receipt.json')==receipt(r),'receipt drift')
    z=score(cfg,v,m)
    def arm(x):return f['tickets'][b['sides'][x]]['arm'] if x in ('A','B') else x
    z.update(preferred=arm(v['decision']),measured=arm(z['outcome']),scope=cfg['scope'],family=cfg['family'],
             versions=dict(guide=_digest(f['guided']),reviewer=_digest(f['reviewer'])),evidence=artifacts,
             authorization=sha(r/'authorization.json'),scorer=sha(Path(__file__)))
    note=[]
    if z['outcome']=='uncertain':note.append('evidence: 不能把噪声范围当成等价范围，优先改善测量精度')
    if z['measured']=='tie':note.append('expert: 接受已验证的接近结果，检查共同盲区，不为分出胜负改题')
    if z['measured']=='plain':note.append('expert: 优先定位可复现实测落后，按一项机制补充可证伪问题')
    if z['correct_choice']==False:note.append('reviewer: 重算成本模型、风险或等价阈值，另用留出题复验')
    if not all(z['coverage'].values()) or len(z['coverage'])<2:note.append('reviewer: 检查定量区间与缺失估计，禁止只扩大区间')
    if z['brier'] is None:note.append('evidence: 缺少可判配对，保持未定，不给评审员记正确')
    if cfg['scope'] in ('history','cpu'):note.append('transfer: 不能作为新设备的发布证据')
    z['advice']=note
    return z

def receipt(r):
    f,b,v,a=approved(r)
    return dict(authorization=sha(r/'authorization.json'),contract_hash=_digest(f['config']),
        implementation=tree(r/'implementation') if (r/'implementation').exists() else {})
def begin(r):
    token=receipt(r)
    path=r/'evidence'
    path.mkdir()
    from dispatch import _write
    _write(path/'receipt.json',token)
    return token
def verify(r):
    z=result(r)
    need(sealed(r,'result')==z,'result changed')
    return z
if __name__=='__main__':
    r=Path(sys.argv[2])
    if sys.argv[1]=='begin':begin(r)
    elif sys.argv[1]=='seal':seal(r,'result',result(r))
    elif sys.argv[1]=='verify':verify(r)
    else:raise SystemExit('begin / seal / verify ROUND')
