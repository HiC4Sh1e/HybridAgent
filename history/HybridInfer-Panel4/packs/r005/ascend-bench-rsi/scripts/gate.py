"""Review stage. Implementation permissions are issued only on a sealed review."""
from dispatch import *
from dispatch import _write
import random
def proposal(p,cfg):
    obj=read(p)
    exact(obj,'mechanism policy model safety verify future')
    spec=cfg['policy']
    need(type(obj['policy'])==dict and set(obj['policy'])==set(spec)
         and all(obj['policy'][k] in choices for k,choices in spec.items()),'invalid policy')
    need(all(words(v) for k,v in obj.items() if k!='policy'),'incomplete proposal')
    text=json.dumps(obj,ensure_ascii=False,separators=(',',':'))
    need(len(text)<=3000 and not re.search(r'(?i)ascend[-_ ](?:serving|bench|design)|skill|guide[/\\.]|T[0-9a-f]{8}\b|(?:高级|基础)专家|题库|题号|我的分组|(?:guided|plain|senior|basic)\s+(?:arm|team|agent|expert)|pick\s+me|(?:^|\W)[ABPRGES](?:0[1-9]|1[0-9])(?!\w)|[a-z]:[/\\]|file://',text),'identity hint or oversized submission')
    return obj

def blind(r):
    f=check(r)
    keys=sorted(f['tickets'])
    random.SystemRandom().shuffle(keys)
    answers={k:proposal(r/'tickets'/k/'proposal.json',f['config']) for k in keys}
    need(not (r/'review').exists() and not (r/'binding.json').exists(),'already dispatched')
    d=r/'review'
    shutil.copytree(r/'public',d)
    shutil.copytree(r/'reviewer',d/'rubric')
    ids=dict(zip('AB',keys))
    for side,k in ids.items():
        _write(d/(side+'.json'),{key:answers[k][key] for key in sorted(answers[k])})
    seal(r,'binding',dict(freeze=sha(r/'freeze.json'),tickets=tree(r/'tickets'),sides=ids,review=tree(d),at=time.time()))
    print('Ready for blind review')
def binding(r):
    f=check(r)
    b=sealed(r,'binding')
    items=tree(r/'review')
    items.pop('verdict.json',None)
    need(b['freeze']==sha(r/'freeze.json') and tree(r/'tickets')==b['tickets'] and items==b['review'],'review or proposal drift')
    return f,b
def validate(v,cfg):
    exact(v,'bound decision why equivalent probabilities plans')
    exact(v['plans'],'A B')
    pred=v['probabilities']
    exact(pred,'A B tie')
    need(all(type(x) in (float,int) and 0<=x<=1 for x in pred.values()) and abs(sum(pred.values())-1)<1e-7,'invalid prediction')
    win=v['decision']
    need(words(v['why']) and words(v['bound']) and win in ('A','B','tie','reject','defer'),'bad review')
    need(type(v['equivalent'])==bool and (not v['equivalent'] or win=='tie'),'equivalent proposals must tie')
    for label,x in v['plans'].items():
        exact(x,'feasible permit range reason falsifier')
        need(type(x['feasible'])==bool and words(x['reason']) and words(x['falsifier']),'missing review')
        pair=x['range']
        need(pair is None or type(pair)==list and len(pair)==2 and all(positive(a) for a in pair) and pair[0]<=pair[1],'invalid range')
        p=x['permit']
        need(p in ('primary','control','none') and (p=='primary')==(win==label),'winner / permit mismatch')
        if win=='reject':need(not x['feasible'],'reject means both infeasible')
        if win=='tie':need(x['feasible'],'cannot tie infeasible plan')
        if p!='none':need(x['feasible'] and win not in ('reject','defer'),'unapproved implementation')
        if p=='control':need(cfg['control']=='isolated','control outside scope')
    return v
def get(r):
    f,b=binding(r)
    v=validate(read(r/'review/verdict.json'),f['config'])
    if f['config']['policy'] and all(len(x)>0 for x in f['config']['policy'].values()):
        a,z=[read(r/'review'/(s+'.json'))['policy'] for s in 'AB']
        if a==z:need(v['decision']=='tie' or v['decision'] in ('reject','defer'),'identical executable policies cannot win')
    return f,b,v
def approve(r):
    f,b,v=get(r)
    need(not (r/'implementation').exists() and not (r/'evidence').exists(),'premature artifacts')
    seal(r,'authorization',dict(parent=sha(r/'binding.json'),verdict=sha(r/'review/verdict.json'),
         contracts={s:dict(permit=x['permit'],proposal=sha(r/'review'/(s+'.json'))) for s,x in v['plans'].items()},at=time.time()))
    for side,x in v['plans'].items():
        if x['permit']=='none':continue
        d=r/'implementation'/side
        shutil.copytree(r/'public',d)
        shutil.copyfile(r/'review'/(side+'.json'),d/'proposal.json')
        print(side,x['permit'])
def approved(r):
    f,b,v=get(r)
    a=sealed(r,'authorization')
    need(a['parent']==sha(r/'binding.json') and a['verdict']==sha(r/'review/verdict.json'),'changed review')
    ok={s:x for s,x in a['contracts'].items() if x['permit']!='none'}
    impl=r/'implementation'
    need(set(p.name for p in impl.iterdir())==set(ok) if impl.exists() else not ok,'unauthorized implementation')
    for side,x in ok.items():
        d=impl/side
        need(x['permit']==v['plans'][side]['permit'] and sha(d/'proposal.json')==x['proposal']==sha(r/'review'/(side+'.json')),'not the approved plan')
        need(all(sha(d/n)==h for n,h in f['public'].items()),'implementation task changed')
    return f,b,v,a
if __name__=='__main__':
    {'blind':blind,'approve':approve,'check':approved}[sys.argv[1]](Path(sys.argv[2]))
