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
    import tempfile
    key=f'r{n:03}'
    c=read(f'contracts/{n}.json')
    d=Path('inputs')/key
    d.mkdir(parents=True)
    shutil.copyfile(root/'source/hybridinfer/core'/c['file'],d/c['file'])
    _write(d/'price.json',read('prices.json')[str(n)])
    text=f"""# {c['title']}

{c['task']}

单所有者 CPU，CPython 3.10.11。选择一个部署策略，policy 恰为 {{"regular":"X或Y","exception":"X或Y"}}，每项实际只写 X 或 Y。regular 是未触发时，exception 是触发时，测试中分别对应 N 和 F。可同选一路。设计路由边界、安全性、回退与验证，保持现有公开语义。两条隔离对照 X、Y 也要测。未授权发布或设备。越快越好，不得牺牲正确性。主指标 op_us 为 0.7N+0.3F，每位置三次取中位，24组交错，实质容差±5%。price.json 为两档独立原语微秒价格，非候选实测。中文约800字，仅方案设计，不执行模型或原型。使用 guide 时只需选择有关的追问，未涉及的设备指标无需展开。

以下仅供评审。按对应合同独立裁决，策略相同必须 tie。合格的落选方案可给 control。另明确是否批准对 X 与 Y 进行隔离复核，说明依据、预估回退次数、主导项价格和可证伪反例。将一行 @cost 加如下 JSON 数组置于 verdict.json 的 bound 末尾。
@cost [[X正常微秒,X强制微秒,Y正常微秒,Y强制微秒],[以上四项各自随同窗公共价格同比伸缩的比例0至1],[A合并微秒,B合并微秒],[独立计数,临界值],[隔离许可]]
后两项说明。独立计数为{c['audit']}。临界值为固定 X 合并耗时，只改变 Y 的 F 档，使 2*(Y合并-X合并)/(X合并+Y合并)=0.05 时 Y 的 F 档绝对微秒数，可为负。保留至少4位有效数字。隔离许可填1或0。不可用模型实测或实现，允许简单算术。只写 verdict.json，不增字段。"""
    (d/'task.md').write_text(text,encoding='utf8',newline='\n')
    cfg=dict(metric='op_us',unit='us/call',direction='min',scope='cpu',family=c['name'],control='isolated',contract='CPU 3be08b8 '+c['title']+'，仅本地隔离验证，正确性先于计时',min_pairs=24,margin=.05,model='same-default-fresh',budget='相同软预算，约3分钟6次工具，800中文字',policy=dict(regular=['X','Y'],exception=['X','Y']),allow=[c['file'],'price.json'])
    _write(d/'objective.json',cfg)
    from dispatch import init as issue_pair
    packs={}
    for m in ('current','prior'):
        p=Path('packs')/key/m
        with tempfile.TemporaryDirectory() as tmp:
            export(Path(tmp)/'roles',method='baseline',reviewer='J4',signals=[c['signal']],refined=m=='prior',challenge=m=='current')
            shutil.copytree(Path(tmp)/'roles',p)
        packs[m]=tree(p)
        issue_pair(Path('drafts')/key/m,d,p)
    l=Path('locks');l.mkdir(exist_ok=True)
    seal(l,key,dict(pack=packs,inputs=tree(d),source=sha(Path('source.zip')),plan=sha(Path('plan.md')),contract=sha(Path(f'contracts/{n}.json')),anchor=sha(Path('anchors.py')),at=time.time()))
    for m in ('current','prior'):
        unit=Path('drafts')/key/m
        print(key,m,*[k for k,v in sealed(unit,'freeze')['tickets'].items() if m=='current' or v['arm']=='guided'])
def issue(n):
    k=f'r{n:03}'
    panel.start(study,Path('inputs')/k,Path('packs')/k/'current')
def board(n):
    r=path(n)
    b=r/'board'
    proc=subprocess.Popen([sys.executable,'-B',str(lab/'panel_host.py'),str(r),'7200'])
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

def locations(n):
    return {'current':path(n),'prior':Path('cross')/path(n).name}
def judges(n):
    return {(m,j):r/'review' if j=='J4' else Path('shadow')/r.name/m for m,r in locations(n).items() for j in ('J4','J3')}

def receive(n):
    from dispatch import check as ticket_check,init as prepare
    key=path(n).name
    l=sealed(Path('locks'),key)
    src={}
    for m in ('current','prior'):
        unit=Path('drafts')/key/m
        f=ticket_check(unit)
        assert f['public']==l['inputs']
        for k,q in f['tickets'].items():
            if m=='prior' and q['arm']=='plain':continue
            p=unit/'tickets'/k/'proposal.json'
            if m=='prior' and not p.exists():continue
            ans=gate.proposal(p,f['config'])
            src[m if q['arm']=='guided' else 'P']=(p,q)
    for m,r in locations(n).items():
        if m not in src or (m=='current' and not r.exists()):continue
        if m=='prior' and not r.exists():prepare(r,Path('inputs')/key,Path('packs')/key/m)
        f=ticket_check(r)
        for k,q in f['tickets'].items():
            p,v=src[m if q['arm']=='guided' else 'P']
            assert q==v
            dest=r/'tickets'/k/'proposal.json'
            assert not dest.exists() or sha(dest)==sha(p)
            shutil.copyfile(p,dest)
        if not (r/'review').exists():gate.blind(r)
        sh=judges(n)[m,'J3']
        if not sh.exists():
            shutil.copytree(r/'review',sh,ignore=shutil.ignore_patterns('rubric','verdict.json'))
            shutil.copytree(REVIEWERS['J3'],sh/'rubric')
            seal(sh.parent,m,tree(sh))
        for k in 'AB':
            q=read(r/'review'/(k+'.json'))
            print(m,k,q['policy'],q['mechanism'][:105])

def pred(v):
    p=json.loads(v['bound'].rsplit('@cost',1)[1].strip())
    assert list(map(len,p))==[4,4,2,2,1]
    assert all(type(x) in (int,float) and __import__('math').isfinite(x) for row in p for x in row)
    assert all(x>0 for x in p[0]+p[2]) and all(0<=x<=1 for x in p[1]) and p[-1][0] in (0,1)
    return p

def check(n):
    fs={}
    for (m,j),p in judges(n).items():
        if not (p/'verdict.json').exists():print(m,j,'pending');continue
        try:
            v=gate.validate(read(p/'verdict.json'),read(p/'objective.json'))
            q=pred(v)
            print(m,j,v['decision'],[v['plans'][k]['permit'] for k in 'AB'],q)
            g=tree(p);fs[m+j]=g.copy();g.pop('verdict.json')
            if j=='J3':assert g==sealed(p.parent,m)
        except Exception as exc:print(m,j,'error',repr(exc))
    return fs

def approve(n):
    for m,r in locations(n).items():
        if (r/'review/verdict.json').exists() and not (r/'authorization.json').exists():
            pred(read(r/'review/verdict.json'))
            gate.approve(r)

def freeze(n):
    fs=check(n)
    assert len(fs)==4
    approve(n)
    for m,r in locations(n).items():gate.approved(r)
    seal(Path('locks'),path(n).name+'-review',dict(judges=fs,at=time.time()))

if __name__=='__main__':globals()[sys.argv[1]](*map(int,sys.argv[2:]))
