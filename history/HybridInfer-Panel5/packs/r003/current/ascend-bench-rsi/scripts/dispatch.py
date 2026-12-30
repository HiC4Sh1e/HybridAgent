"""Make matched role packets and bind each stage to its predecessor."""
import hashlib,json,math,os,re,secrets,shutil,sys,time
from pathlib import Path
from hybridrsi.experiment import _write,_digest
HERE=Path(__file__).resolve().parent
def need(condition,message):
    if not condition: raise ValueError(message)
def read(p):
    def unique(pairs):
        need(len(dict(pairs))==len(pairs),'duplicate JSON key')
        return dict(pairs)
    return json.loads(Path(p).read_text(encoding='utf-8-sig'),object_pairs_hook=unique,
                      parse_constant=lambda s:need(False,'nonfinite number'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def tree(p):
    need(p.is_dir() and not p.is_symlink(),'missing or linked directory')
    result={}
    for f in sorted(p.rglob('*')):
        need(not f.is_symlink(),'linked material')
        if f.is_file():result[f.relative_to(p).as_posix()]=sha(f)
    return result
def exact(obj,fields):
    need(type(obj)==dict and set(obj)==set(fields.split()),'invalid fields: '+str(fields))
def positive(n):return type(n) in (float,int) and math.isfinite(n) and n>0
def words(s):return type(s)==str and bool(s.strip())
def seal(r,name,payload):
    p=r/(name+'.json')
    need(not p.exists() and not p.with_suffix('.sha256').exists(),'stage already sealed: '+name)
    _write(p,payload)
    p.with_suffix('.sha256').write_text(sha(p),encoding='ascii')
def sealed(r,name):
    p=r/(name+'.json')
    need(sha(p)==p.with_suffix('.sha256').read_text(encoding='ascii'),'stage changed: '+name)
    return read(p)
def init(r,inputs,skills):
    need(not r.exists(),'fresh round directory required')
    cfg=read(inputs/'objective.json')
    exact(cfg,'metric unit direction scope family control contract min_pairs margin model budget policy allow')
    need(cfg['direction'] in ('min','max') and cfg['scope'] in ('cpu','history','npu','service')
         and cfg['control'] in ('isolated','none') and positive(cfg['margin']) and cfg['margin']<1,'invalid objective')
    need(type(cfg['min_pairs'])==int and cfg['min_pairs']>=3 and type(cfg['policy'])==dict,'invalid matrix')
    need(all(words(cfg[k]) for k in ('metric','unit','model','budget','contract','family')),'missing execution contract')
    need(not cfg['contract'].startswith('填写'),'fill measurement contract')
    public=tree(inputs)
    need(all('__pycache__' not in p for p in public),'unexpected caches in inputs')
    need(set(public)=={'objective.json','task.md',*cfg['allow']} and
         all(re.fullmatch('[A-Za-z0-9_-]+[.](?:md|json|csv|py|txt)',k) and k.lower() not in
         ('a.json','b.json','proposal.json','verdict.json','instructions.md') for k in cfg['allow']),'unexpected public file')
    reviewer=skills/'ascend-design-review'
    senior=skills/'ascend-serving-eval'
    need((senior/'references/questions.json').is_file() and (reviewer/'SKILL.md').is_file(),'missing skills')
    r.mkdir(parents=True)
    shutil.copytree(inputs,r/'public')
    shutil.copytree(reviewer,r/'reviewer')
    tickets={}
    for arm in ('guided','plain'):
        key='T'+secrets.token_hex(4)
        path=r/'tickets'/key
        shutil.copytree(inputs,path)
        shutil.copyfile(HERE.parent/'references/expert.md',path/'instructions.md')
        if arm=='guided':shutil.copytree(senior,path/'guide')
        tickets[key]=dict(arm=arm,inputs=tree(path))
    seal(r,'freeze',dict(config=cfg,public=public,reviewer=tree(reviewer),guided=tree(senior),
                         instructions=sha(path/'instructions.md'),tickets=tickets,at=time.time()))
    print(*sorted(tickets))
def check(r):
    f=sealed(r,'freeze')
    need(tree(r/'public')==f['public'] and tree(r/'reviewer')==f['reviewer'],'public or reviewer changed')
    need({p.name for p in (r/'tickets').iterdir()}==set(f['tickets']),'unexpected ticket')
    for key,t in f['tickets'].items():
        items=tree(r/'tickets'/key)
        items.pop('proposal.json',None)
        need(items==t['inputs'],'changed expert input or unauthorized implementation')
    return f
if __name__=='__main__':init(*map(Path,sys.argv[1:]))
