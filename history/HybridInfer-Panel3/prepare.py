from pathlib import Path
import shutil,json,hashlib,sys,os,secrets,subprocess,time
from itertools import chain
root=Path(__file__).resolve().parent
os.chdir(root)
lab=Path("skills/ascend-bench-rsi/scripts")
sys.path.insert(0,str(lab))
from dispatch import read,tree,seal,sha,check,sealed,_write,need
import panel,gate
study=Path("study")
def put(n,name,title,metric,unit,files,task,hidden,c1,c2,signals):
    x=Path("inputs")/str(n)
    x.mkdir(parents=True)
    for file in files.split():
        p=Path('source/hybridinfer')/file
        shutil.copyfile(p,x/p.name)
    (x/'task.md').write_text('# '+title+'\n\n'+task+'\n\n设计一个可实现的首选架构，policy 为空对象。不限制数据结构。只在本地隔离 CPU 原型验证，未评审不实施。主指标 '+metric+'（'+unit+'，越低越好），按公开工作负载以及未公开变体检查正确性，全部通过再计时。每位置三次中位数，18 对交替顺序，实质接近 ±5%。只交方案，约 1100 中文字符。不写代码，不泄露身份、路径或题号，无需引用来源。使用 Python 3.10 标准库及随附引擎已有依赖。\n',encoding='utf8')
    _write(x/'objective.json',dict(metric=metric,unit=unit,direction='min',scope='cpu',family=name,control='isolated',contract='HybridInfer CPU 49f7d157 起点，独立任务快照 CPU 单线程 '+title+'，按任务合同验证后计时。',min_pairs=18,margin=.05,model='same-default-fresh',budget='相同软预算 6次工具 3分钟 1100中文字符',policy={},allow=[Path(f).name for f in files.split()]))
    h=Path('hidden');h.mkdir(exist_ok=True)
    seal(h,str(n),dict(signals=signals,task=tree(x),hidden=hidden,c1=c1,c2=c2,plan=sha(Path('plan.md')),adaptor='run.py CPU '+name+' inputs held out, fresh per invocation'))
def launch(n):
    key=f'r{n:03}'
    inp=Path("inputs")/str(n)
    assert tree(inp)==sealed(Path('hidden'),str(n))['task']
    panel.start(study,inp,Path('skills'))
    if not (Path('extra')/key/'index.sha256').is_file():extra(n)
def extra(n):
    key=f"r{n:03}"
    inp=Path("inputs")/str(n)
    r=study/'rounds'/key
    extras=Path('extra')/key
    extras.mkdir(parents=True)
    sides={}
    for ver in ['O0','O1','M1']:
        k='T'+secrets.token_hex(4)
        p=extras/k
        shutil.copytree(inp,p)
        shutil.copyfile(lab.parent/'references/expert.md',p/'instructions.md')
        shutil.copytree(Path('old/ascend-serving-eval'),p/'guide')
        if ver.startswith('M'):shutil.copyfile('skills/ascend-serving-eval/SKILL.md',p/'guide/SKILL.md')
        if ver.endswith('1'):
            from followup import apply
            apply(p/'guide',sealed(Path('hidden'),str(n))['signals'])
        sides[k]=dict(ver=ver,inputs=tree(p))
    seal(extras,'index',sides)
    print('extra',*sorted(sides),flush=True)
def board(n):
    r=study/'rounds'/f'r{n:03}'
    b=r/'board'
    proc=subprocess.Popen([sys.executable,'-B',str(lab/'panel_host.py'),str(r),'2700'])
    for i in range(600):
        if (b/'shared_board.json').exists():break
        time.sleep(.1)
    def agent(*args):
        return subprocess.check_output([sys.executable,'-B','-m','hybridrsi','agent',*map(str,args)],encoding='utf8')
    agent('watch',b)
    rev=read(b/'shared_board.json')['revision']
    print('submitting revision',rev,agent('try',b,'panel','--revision',rev,'--why','同卷评审与分离验证，冻结后检查正确性和局部成本'),flush=True)
    rc=proc.wait()
    print('board',read(b/'shared_board.json')['stage'],rc)
    sys.exit(rc)
def lock(n):
    key=f'r{n:03}'
    r=study/'rounds'/key
    gate.blind(r)
    for prefix,ver in [('mirror','previous'),('shadow','challenger')]:
        d=Path(prefix)/key
        shutil.copytree(r/'public',d)
        for s in 'AB':shutil.copyfile(r/'review'/(s+'.json'),d/(s+'.json'))
        shutil.copytree(ver,d/'rubric')
        seal(d.parent,key,tree(d))
def approve(n):
    k=f'r{n:03}'
    r=study/'rounds'/k
    cfg=read(r/'public/objective.json')
    snapshots={}
    for prefix in ['mirror','shadow']:
        s=Path(prefix)/k
        x=tree(s);x.pop('verdict.json')
        assert sealed(s.parent,k)==x
        v=gate.validate(read(s/'verdict.json'),cfg)
        snapshots[prefix]=tree(s)
        print(prefix,v['decision'])
    a=Path('extra')/k
    for e,i in sealed(a,'index').items():
        j=tree(a/e);j.pop('proposal.json')
        assert j==i['inputs']
        gate.proposal(a/e/'proposal.json',cfg)
    seal(Path('records'),k,dict(held=tree(a),mirrors=snapshots,at=time.time()))
    if (r/"authorization.sha256").exists():gate.approved(r)
    else:gate.approve(r)
    print('main',read(r/'review/verdict.json')['decision'])
if __name__=='__main__':globals()[sys.argv[1]](int(sys.argv[2]))
