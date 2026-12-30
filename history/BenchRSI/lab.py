"""HybridRSI experiment adapter for paired reviews. No implicit agent execution."""
from __future__ import annotations
import argparse,hashlib,random,json,sys,shutil,time,os,itertools,math,re,statistics
from pathlib import Path
from collections import Counter,defaultdict
from hybridrsi.control import Board
from hybridrsi.experiment import _write,_digest

def require(ok,msg):
    if not ok:raise ValueError(msg)
def read(p):
    def nodup(pairs):
        require(len(dict(pairs))==len(pairs),f"duplicate key in {p}")
        return dict(pairs)
    return json.loads(Path(p).read_text(encoding="utf-8-sig"),object_pairs_hook=nodup)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def tree(p):
    return {f.relative_to(p).as_posix():digest(f) for f in sorted(p.rglob("*")) if f.is_file() and "__pycache__" not in f.parts}
def snap(root,plan):
    data={p:tree(root/p) for p in ('versions','packs')}
    data.update({p:digest(root/p) for p in ('instructions.md','plan.json')})
    return data
def guide(root,which,ids):
    q,s=which
    if not q and not s:return ""
    src=root/'versions'
    text=(src/s/'SKILL.md').read_text(encoding='utf8')
    items={row["id"]:row for row in read(src/q/'references/questions.json')}
    return text+"\n\n## 本次相关题面\n\n"+"\n\n".join(i+"　"+items[i]["question"] for i in ids)+"\n"
def freeze(root):
    plan=read(root/"plan.json")
    run=root/"run"
    require(not run.exists(),"frozen run exists; create a new experiment directory")
    topics=plan["topics"]
    require(set(topics)==set(p.name for p in (root/"packs").iterdir() if p.is_dir()),"mismatched packs")
    require(set(plan['arms'])=={'free','base','q','s','joint'} and type(plan['repeats'])==int and plan['repeats']>=1,"arm or repeat mismatch")
    require(set(plan["arms"])==set(["free","base","q","s","joint"]) and plan['arms']==dict(free=[None,None],base=['base','base'],q=['joint','base'],s=['base','joint'],joint=['joint','joint']),"arm binding")
    for name in topics:
        p=root/'packs'/name
        require(re.fullmatch('[a-zA-Z0-9_-]+',name),"invalid family")
        t=read(p/'private/truth.json')
        require(len({x['id'] for x in t})==len(t) and set(x['kind'] for x in t)=={'defect','clean'},"require clean and faulty cases")
        require(all(x.get("severity") in ("P0","P1","P2") and x.get('match') for x in t),"invalid rubric")
        require((p/'private/oracle.py').is_file(),"no oracle")
        require({"engine.py","contract.md"}<=set(tree(p/'public')),"missing public inputs")
        for w in plan['arms'].values():guide(root,w,topics[name])
    rng=random.Random(plan['seed'])
    mapping={}
    keys=list(plan['arms'])
    rng.shuffle(keys)
    jobs=[]
    for r in range(1,plan['repeats']+1):
        names=list(topics)
        rng.shuffle(names)
        for k in range(len(keys)):
            for i,name in enumerate(names):
                jobs.append((name,keys[(i+k+r-1)%len(keys)],r))
    tickets=rng.sample(range(101,9999),len(jobs))
    for tid,(name,arm,r) in zip(tickets,jobs):
        key=f"T{tid:04d}"
        d=run/'tickets'/key
        shutil.copytree(root/'packs'/name/'public',d)
        shutil.copy(root/'instructions.md',d/'instructions.md')
        g=guide(root,plan["arms"][arm],topics[name])
        if g:(d/"guide.md").write_text(g,encoding="utf8",newline="\n")
        mapping[key]=dict(family=name,arm=arm,rep=r,guide_chars=len(g),inputs=tree(d))
    freeze=dict(plan=plan,inputs=snap(root,plan),tickets=mapping,order=list(mapping),at=time.time())
    _write(run/'freeze.json',freeze)
    (run/'seal.txt').write_text(_digest(freeze),encoding="ascii")
    return freeze
def check(root):
    run=root/'run'
    f=read(run/'freeze.json')
    require((run/'seal.txt').read_text(encoding='ascii').strip()==_digest(f),'freeze changed')
    require(snap(root,f['plan'])==f['inputs'],'stale study, inputs changed')
    for ticket,info in f['tickets'].items():
        d=run/'tickets'/ticket
        require(all((d/k).is_file() and digest(d/k)==v for k,v in info['inputs'].items()),'ticket input changed '+ticket)
    return f
def validate_answer(d,cap):
    a=read(d/'answer.json')
    require(type(a)==dict and type(a.get('claims'))==list and len(a['claims'])<=cap and type(a.get('checks'))==list,'invalid answer '+str(d))
    for claim in a['claims']:
        require(all(isinstance(claim.get(k),str) and claim[k].strip() for k in ('id','location','trigger','expected','observed','impact')),'invalid claim '+str(d))
    require(len({x['id'] for x in a['claims']})==len(a['claims']) and all(isinstance(c,str) and c.strip() for c in a['checks']),'bad answer fields')
    return a

def preregister(root):
    from cycle import dataset
    p=read(root/'plan.json')
    require(p['revision']!='NEXT' and p['hypothesis'].strip() and p['topics'],'empty candidate hypothesis, revision or cases')
    require(1<=p['repeats']<=30 and p['topics'] and 5*len(p['topics'])*p['repeats']<9800,'budget')
    retired=read(root/'carry.json')['retired'] if (root/'carry.json').exists() else []
    require(not set(retired).intersection(dataset(root)),'a previous holdout was used')
    keys={n: read(root/'versions'/n/'references/questions.json') for n in ('base','joint')}
    cards=lambda rows:{q["id"]:(q["required"],q["priority"]) for q in rows}
    require(cards(keys['base'])==cards(keys['joint']),'question identity or priority changed; run a separate protocol')
    require(all(len(v)==len(set(v)) and v and set(v)<=set(cards(keys["base"])) for v in p['topics'].values()),'unknown or repeated question id')
    require(all(f.name not in ['answer.json','guide.md','probe.py','instructions.md'] and not f.is_symlink()
                for f in (root/'packs').glob('*/public/*')),'forbidden public file')
    require(sum(1 for x in (root/'versions/base').rglob('*') if x.is_file())>0,'missing version')
    return freeze(root)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument('op',choices=['freeze','check','status'])
    args=p.parse_args()
    root=Path.cwd()
    frozen=preregister(root) if args.op=='freeze' else check(root)
    print('tickets',len(frozen['order']),_digest(frozen))
    for key in frozen['order']:
        end=(root/'run/tickets'/key/'answer.json').exists()
        if end and args.op=='check':validate_answer(root/'run/tickets'/key,frozen['plan']['budget']['claims'])
        print(key,'submitted' if end else 'waiting')
