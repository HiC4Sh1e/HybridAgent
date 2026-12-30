"""Sequential, finite campaigns of independently reviewed design problems."""
import argparse,sys
from pathlib import Path
from dispatch import _write,_digest,read,sha,sealed,seal,init,check,need,tree
from measure import verify
from guidance import assess

def outcome(r):
    f=check(r)
    z=verify(r)
    board=read(r/'board/shared_board.json')
    need(board['stage']=='finished' and board['rounds']==1 and board['adopted'] is False and
         board['plan_digest']==sha(r/'freeze.json') and board['last']['result']==sha(r/'result.json'),
         'wrong board or unfinished worker')
    cfg=f['config']
    v=read(r/'review/verdict.json')
    statuses={k:x['status'] for k,x in read(r/'evidence/measurement.json')['outcomes'].items()}
    g=assess(z['preferred'],z['measured'],statuses)
    return dict(guidance=g,task=_digest(f['public']),family=cfg['family'],seal=sha(r/'result.json'),
         versions=z['versions'],execution=_digest([cfg['model'],cfg['budget'],f['instructions'],z['scorer']]),
         scope=z['scope'],preferred=z['preferred'],measured=z['measured'],forecast=z['brier'],
         equivalent=v['equivalent'],calibrated=z['correct_choice'],regret=z['regret'],advice=z['advice'])
def summarize(rows,cap=5,patience=3,target=3):
    need(1<=target and 1<=patience<=cap and len(rows)<=cap,'invalid campaign budget')
    streak=0
    clean=0
    pairs=0
    last=None
    for x in rows:
        version=(x['versions'],x['execution'],x['scope'])
        if last:
            need(sum(x['versions'][k]!=last[0][k] for k in ('guide','reviewer'))<=1,
                 'change either the expert material or reviewer, never both')
        if version!=last:clean=0
        last=version
        if x['forecast'] is not None:pairs+=1
        success=x['guidance']['acceptable']
        clean=clean+1 if success else 0
        streak=0 if success else streak+1
    n=len(rows)
    chosen=sum(x['preferred']=='guided' for x in rows)
    verified=sum(x['measured']=='guided' for x in rows)
    counts={k:sum(x['guidance']['state']==k for x in rows) for k in ('better','close','worse','unresolved','quality_or_evidence_gap')}
    sufficient=counts['better']+counts['close']
    state=('sufficient_review' if clean>=target else 'limit' if n>=cap else
           'redesign' if streak>=patience else 'continue')
    return dict(state=state,rounds=n,max_rounds=cap,remaining=cap-n,preferred_guided=chosen,
        preferred_rate=chosen/n if n else None,measured_guided=verified,scorable=pairs,
        guidance_counts=counts,acceptable=sufficient,acceptable_rate=sufficient/n if n else None,
        preferred_ties=sum(x['preferred']=='tie' for x in rows),all_preferred=n>0 and chosen==n,
        acceptable_streak=clean,without_confirmation=streak,
        allow_auto_adoption=False,advice=rows[-1]['advice'] if rows else [])
def config(root):
    opts=sealed(root,'campaign')
    need(opts['tools']=={n:sha(Path(__file__).with_name(n)) for n in opts['tools']},'campaign tools changed')
    return opts
def create(root,cap=5,patience=3,target=3):
    need(not root.exists(),'new campaign required')
    need(cap>0 and patience>0 and target>0,'positive budget required')
    # A low budget does not reduce the evidence required for a successful close.
    target=max(1,target)
    patience=min(patience,cap)
    summarize([],cap,patience,target)
    root.mkdir(parents=True)
    (root/'rounds').mkdir()
    tools={name+'.py':sha(Path(__file__).with_name(name+'.py')) for name in ('panel','dispatch','gate','measure','panel_host','raw_pairs','guidance')}
    seal(root,'campaign',dict(cap=cap,patience=patience,target=target,tools=tools))
def status(root):
    opts=config(root)
    manifest=sha(root/'campaign.json')
    log=[]
    pending=None
    used=set()
    rounds=sorted((root/'rounds').iterdir())
    params={k:opts[k] for k in ('cap','patience','target')}
    for i,r in enumerate(rounds,1):
        need(summarize(log,**params)['state']=='continue','campaign already stopped')
        need(r.name==f'r{i:03}' and r.is_dir(),'missing or reordered round')
        f=check(r)
        need(sealed(r,'link')==dict(previous=manifest,freeze=sha(r/'freeze.json')),'broken history')
        family=f['config']['family']
        scenario=f['public']['task.md']
        need(family not in used and scenario not in used,'reused scenario')
        used.update([family,scenario])
        if not (r/'result.sha256').exists():
            need(i==len(rounds),'skipped round')
            pending=r.name
            break
        entry=outcome(r)
        manifest=_digest([manifest,entry])
        log.append(entry)
    totals=summarize(log,**params)
    return dict(**totals,pending=pending,history=log,head=manifest)
def start(root,inputs,skills):
    report=status(root)
    need(report['state']=='continue' and not report['pending'],'finish pending work or respect stop')
    cfg=read(inputs/'objective.json')
    for i,item in enumerate(report['history'],1):
        earlier=sealed(root/'rounds'/f'r{i:03}','freeze')
        need(item['family']!=cfg['family'] and sha(inputs/'task.md')!=earlier['public']['task.md'],'use a fresh family')
    versions=dict(guide=_digest(tree(skills/'ascend-serving-eval')),reviewer=_digest(tree(skills/'ascend-design-review')))
    if report['history']:
        last=report['history'][-1]['versions']
        need(sum(versions[k]!=last[k] for k in versions)<=1,'change one axis at a time')
    r=root/'rounds'/('r%03d'%(report['rounds']+1))
    init(r,inputs,skills)
    seal(r,'link',dict(previous=report['head'],freeze=sha(r/'freeze.json')))
    print(r)

if __name__=='__main__':
    import json
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='op',required=True)
    c=sub.add_parser('create')
    c.add_argument('root',type=Path)
    for name,default in [('cap',5),('patience',3),('target',3)]:c.add_argument('--'+name,type=int,default=default)
    a=sub.add_parser('start')
    for k in ('root','inputs','skills'):a.add_argument(k,type=Path)
    sub.add_parser('status').add_argument('root',type=Path)
    x=p.parse_args()
    if x.op=='create':create(x.root,x.cap,x.patience,x.target)
    if x.op=='start':start(x.root,x.inputs,x.skills)
    if x.op=='status':print(json.dumps(status(x.root),ensure_ascii=False,indent=2))
