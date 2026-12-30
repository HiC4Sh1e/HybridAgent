from pathlib import Path
import sys, shutil, os, json, time, secrets, subprocess, random
root=Path(__file__).resolve().parent
os.chdir(root)
repo=root.parents[1]
prev=root.parent/'HybridInfer-Panel3'
sys.path.insert(0,str(repo/'tools'))
from export_skills import export,REVIEWERS
lab=repo/'skills/ascend-bench-rsi/scripts'
sys.path.insert(0,str(lab))
sys.path.insert(0,str(root/'source'))
from dispatch import read,tree,seal,sealed,sha,need,_write,_digest
import panel,gate
study=Path('study')
def path(n):return study/'rounds'/f'r{n:03}'
def init():
    panel.create(study,5,5,5)
def make(n):
    x=read(f'contracts/{n}.json')
    key=f'r{n:03}'
    d=Path('inputs')/key
    d.mkdir(parents=True,exist_ok=True)
    for f in x['files']:
        shutil.copyfile(root/'source/hybridinfer/core'/f,d/f)
    shutil.copyfile('public_cost.json',d/'cost.json')
    audit=x['audit']
    txt=f"""# {x['title']}

{x['task']}

公共合同。单所有者 CPU，CPython 3.10.11，标准库及已有 Torch/NumPy。只改所述接口，设计开放，不改模型，不能跨调用记忆输入。四档按所列顺序权重10%、20%、30%、40%。主指标 op_us 是每次调用的加权平均微秒，越低越好。24 对交错，每个位置三次中位，实质容差 ±5%。cost.json 是同机独立原语中位微秒，非候选实测。只交一个方案，policy 为空对象，中文约 1000 字，注意交付合同，不写代码。
以下仅给评审员。独立于两案有一个算量复核题。{audit} 将预测附在 verdict.json 的 bound 字符串最后一行，严格按 @cost 后一个 JSON 数组写，格式 @cost [[A四档微秒],[B四档微秒],[A加权微秒,B加权微秒],[复核题三个数]]。全部正数，至少三位有效数字，范围仍按原合同填写，按本地授权可给隔离对照。必须说明单价假设和本题真实路径。不得把复核题的数字用于两案。"""
    (d/'task.md').write_text(txt,encoding='utf8',newline='\n')
    cfg=dict(metric='op_us',unit='us/call',direction='min',scope='cpu',family=x['name'],control='isolated',contract='CPU 98e1ef0 '+x['title']+'，仅本地隔离验证，正确性先于计时',min_pairs=24,margin=.05,model='same-default-fresh',budget='相同软预算，约 3 分钟，6 次工具，1000 中文字',policy={},allow=[*x['files'],'cost.json'])
    _write(d/'objective.json',cfg)
    pack=Path('packs')/key
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        export(Path(tmp)/'roles',reviewer='J3',signals=[x['signal']],refined=True)
        shutil.copytree(Path(tmp)/'roles',pack)
    extra=Path('extra')/key
    arms={}
    for role in ['M0','M1']:
        name='T'+secrets.token_hex(4)
        p=extra/name
        shutil.copytree(d,p)
        shutil.copyfile(lab.parent/'references/expert.md',p/'instructions.md')
        shutil.copytree(repo/'skills/ascend-serving-eval',p/'guide')
        if role=='M1':
            sys.path.insert(0,str(prev))
            from followup import apply
            apply(p/'guide',[x['signal']])
        arms[name]=dict(role=role,inputs=tree(p))
    Path('locks').mkdir(exist_ok=True)
    seal(Path('locks'),key,dict(inputs=tree(d),extra=arms,contract=sha(Path(f'contracts/{n}.json')),plan=sha(Path('plan.md')),source=sha(Path('source.zip')),pack=tree(pack),time=time.time()))
    print(key,*sorted(arms))
def issue(n):
    k=f'r{n:03}'
    panel.start(study,Path('inputs')/k,Path('packs')/k)
def board(n):
    r=path(n)
    b=r/'board'
    proc=subprocess.Popen([sys.executable,'-B',str(lab/'panel_host.py'),str(r),'3600'])
    for i in range(600):
        if (b/'shared_board.json').exists():break
        time.sleep(.1)
    def agent(*args):
        return subprocess.check_output([sys.executable,'-B','-m','hybridrsi','agent',*map(str,args)],encoding='utf8')
    agent('watch',b)
    rev=read(b/'shared_board.json')['revision']
    print('submitted',rev,agent('try',b,'panel','--revision',rev,'--why','预先封存成本与反例，正确性先验，逐档复算'),flush=True)
    rc=proc.wait()
    print(read(b/'shared_board.json')['stage'],rc)
    sys.exit(rc)
def blind(n):
    r=path(n)
    gate.blind(r)
    for j in ['J0','J2']:
        p=Path('shadow')/r.name/j
        shutil.copytree(r/'review',p,ignore=shutil.ignore_patterns('rubric'))
        shutil.copytree(REVIEWERS[j],p/'rubric')
        seal(p.parent,j,tree(p))
    for s in 'AB':
        print(s,read(r/'review'/(s+'.json'))['mechanism'])
def judges(r):
    return dict(J0=Path('shadow')/r.name/'J0',J2=Path('shadow')/r.name/'J2',J3=r/'review')
def predictions(v):
    q=json.loads(v['bound'].rsplit('@cost',1)[1].strip())
    assert list(map(len,q))==[4,4,2,3] and all(type(x) in (int,float) and x>0 for a in q for x in a)
    return q
def check(n):
    r=path(n)
    cfg=read(r/'public/objective.json')
    fs={}
    for j,p in judges(r).items():
        if not (p/'verdict.json').exists():print(j,'pending');continue
        v=gate.validate(read(p/'verdict.json'),cfg)
        print(j,v['decision'],[v['plans'][k]['permit'] for k in 'AB'],predictions(v))
        f=tree(p)
        if j!='J3':
            g=f.copy();g.pop('verdict.json')
            assert g==sealed(p.parent,j)
        fs[j]=f
    return fs
def approve(n):
    r=path(n)
    check(n)
    if not (r/'authorization.sha256').exists():gate.approve(r)
def freeze(n):
    r=path(n)
    fs=check(n);assert len(fs)==3
    gate.approved(r)
    seal(Path('locks'),r.name+'-review',dict(judges=fs,at=time.time()))
if __name__=='__main__':globals()[sys.argv[1]](*[int(i) for i in sys.argv[2:]])
