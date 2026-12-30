"""Evaluate paired reviews, with all treatment labels kept from the judge."""
from pathlib import Path
import sys,math,random,itertools
from collections import Counter,defaultdict
from statistics import mean
from lab import require,read,check,_write,_digest,validate_answer,digest
from review import verify

def judge_sheet(ticket,labels,answer,truth,trace,grade):
    require(set(grade)=={"labels","extra"} and set(grade['labels'])==set(truth),"missing or extra rubric for "+ticket)
    used=set()
    claim_ids={c['id'] for c in answer['claims']}
    detail={}
    for key,item in truth.items():
        result=grade["labels"][key]
        allowed={"defect":{"verified","seen","miss"},"clean":{"alarm","cleared","silent"}}[item["kind"]]
        state=result["state"]
        require(state in allowed and str(result['why']).strip(),ticket+' '+key+' invalid')
        claim=result["claim"]
        if state in ("verified","seen","alarm"):
            require(claim in claim_ids and claim not in used,"unmatched or double counted "+ticket+':'+str(claim))
            used.add(claim)
        else: require(claim=="","unmatched item must have empty claim")
        if state=="verified":
            require(trace["rc"]==0 and str(trace['stdout']).strip(),"no successful replay "+ticket)
        detail[key]=state
    require(set(grade['extra'])==claim_ids-used,'unadjudicated claims '+ticket)
    for a in grade['extra'].values():
        require(a["state"] in {'duplicate','false','valid_extra','unknown'} and str(a['why']).strip(),'unknown extra')
    c=Counter(detail.values())+Counter(v["state"] for v in grade['extra'].values())
    n=sum(item['kind']=='defect' for item in truth.values())
    clean=len(truth)-n
    return dict(ticket=ticket,**labels,detail=detail,verified=c["verified"],detected=c["verified"]+c["seen"],
                opportunities=n,clean=clean,cleared=c["cleared"],alarm=c["alarm"],extra_fp=c["false"],
                unknown=c["unknown"],extra_true=c["valid_extra"],duplicate=c["duplicate"],
                replay=trace['rc']==0,recall=c["verified"]/n,coverage=c['cleared']/clean,
                fp=c['false']+c['alarm'],claims=len(claim_ids))

def paired(deltas):
    rng=random.Random(202612)
    n=len(deltas)
    boots=sorted(mean(rng.choices(deltas,k=n)) for _ in range(5000))
    a=sum(v>0 for v in deltas)
    b=sum(v<0 for v in deltas)
    t=a+b
    return dict(mean=mean(deltas),ci=[boots[124],boots[4874]],wins=a,ties=n-t,losses=b,
                p_sign=min(1,2*sum(math.comb(t,k) for k in range(min(a,b)+1))/2**t))

def summary(rows):
    result={}
    for arm in ('free','base','q','s','joint'):
        items=[x for x in rows if x['arm']==arm]
        r={k:sum(x[k] for x in items) for k in ('claims','detected','verified','opportunities','clean','cleared','alarm','fp','unknown','extra_true','duplicate','replay','guide_chars')}
        r.update(macro=mean(x['recall'] for x in items),negative=mean(x['coverage'] for x in items))
        denom=r["detected"]+r["fp"]
        r["known_precision"]=r["detected"]/denom if denom else None
        result[arm]=r
    return result

def decide(plan,rows,truths,disputes):
    names=list(plan['topics'])
    reps=plan['repeats']
    arms=list(plan['arms'])
    by={(r['family'],r['rep'],r['arm']):r for r in rows}
    expected=set(itertools.product(names,range(1,reps+1),arms))
    require(set(by)==expected and len(by)==len(rows),'not a complete paired experiment')
    stats=summary(rows)
    base=stats['base']
    trial=stats['joint']
    families={}
    regressions=[]
    new_fp=[]
    for name in names:
        scores={a:mean(by[name,r,a]['recall'] for r in range(1,reps+1)) for a in arms}
        families[name]=scores
        for r in range(1,reps+1):
            pair=[by[name,r,x] for x in ('base','joint')]
            for k,t in truths[name].items():
                before,after=(x['detail'][k] for x in pair)
                if t['kind']=='defect' and t['severity']=='P0':
                    if (before=='verified' and after!='verified') or (before=='seen' and after=='miss'):
                        regressions.append([name,r,k])
            if pair[1]['fp']>pair[0]['fp']:new_fp.append([name,r])
    diffs=[m['joint']-m['base'] for m in families.values()]
    effect=paired(diffs)
    a={k:v['macro'] for k,v in stats.items()}
    factors={"question":a['q']-a['base'],"skill":a['s']-a['base'],
             "interaction":a['joint']-a['q']-a['s']+a['base'],"joint_free":a['joint']-a['free']}
    g=plan['gates']
    reasons=[]
    def gate(condition,why):
        if not condition:reasons.append(why)
    gate(not disputes,"合同或标准答案存在争议")
    gate(len(names)>=g['min_families'],"独立场景族数不足")
    gate(reps>=g['min_repeats'],"每组独立重复数不足")
    gate(effect['ci'][0]>g['min_gain'],"召回提升区间下界未超过最小收益")
    gate(effect['p_sign']<=g['alpha'],"双侧符号检验未过线")
    gate(not g['no_new_p0_miss'] or not regressions,"新增严重漏检或实证降级")
    gate(trial['fp']-base['fp']<=g['max_extra_false'] and not new_fp,"存在新增误报")
    gate(trial['negative']>=g['min_negative_coverage'],"正确对照确认覆盖不足")
    gate(trial['guide_chars']<=g['max_prompt_ratio']*base['guide_chars'],"指导材料膨胀过大")
    gate(not any(x['unknown'] for x in rows if x['arm'] in ('base','joint')),"存在待仲裁的额外指控")
    gate(all(x['replay'] for x in rows),"探针未全部成功运行")
    nxt=[]
    if disputes:nxt.append("先澄清冲突合同并更换受污染的留出族")
    if regressions or new_fp:nxt.append("先修复严重漏检或错误指控，再做内容优化")
    if trial['negative']<g['min_negative_coverage']:nxt.append("引入明确的无缺陷证据要求，禁止将未审查计为正确")
    if all(x['macro']==1 for x in stats.values()):nxt.append("所有组达到上限，增加更难的独立跨阶段组合场景")
    if reasons:nxt.append("保持现行版，用新场景和新上下文再验证")
    else:nxt.append("仅建议独立新集复验，不能据此更新基线")
    return dict(summary=stats,by_family=families,gain=effect['mean'],paired=effect,
                factors=factors,regressions=regressions,new_fp=new_fp,disputes=disputes,
                screen="hold" if reasons else "eligible_for_replication",reasons=reasons,next=nxt,
                adoption=False,rows=rows)

def evaluate(root):
    f=check(root)
    work=root/'run'
    bindings=verify(work,f)
    truths={}; sheets={}; disputes=[]; scores=[]
    adjudications={}
    for name in f['plan']['topics']:
        truths[name]={x['id']:x for x in read(root/'packs'/name/'private/truth.json')}
        p=work/'grades'/f'{name}.json'
        adjudications[name]=digest(p)
        sheet=read(p)
        require(isinstance(sheet['disputes'],list),'dispute format')
        disputes.extend(sheet['disputes'])
        expected={Path(v).name for v in bindings.values() if Path(v).parent.name==name}
        require(set(sheet['cases'])==expected,'missing judgement for '+name)
        sheets[name]=sheet['cases']
    for tid in f['order']:
        info=f['tickets'][tid]
        n=info['family']
        path=work/'judges'/bindings[tid]
        require(path.parent.name==n,'wrong evaluation family')
        answer=validate_answer(path,f['plan']['budget']['claims'])
        trace=read(path/'trace.json')
        grade=sheets[n][path.name]
        labels={k:v for k,v in info.items() if k!='inputs'}
        scores.append(judge_sheet(tid,labels,answer,truths[n],trace,grade))
    result=decide(f['plan'],scores,truths,disputes)
    result.update(freeze=_digest(f),adjudications=adjudications,scorer=digest(Path(__file__)),
                  evidence=_digest(read(work/'bindings.json')))
    return result
if __name__=='__main__':
    root=Path.cwd()
    target=root/'run/decision.json'
    result=evaluate(root)
    if target.exists():require(read(target)==result,'submitted decision differs. Preserve the run and audit differences.')
    else:_write(target,result)
    print(result['screen'],result['paired'],result['reasons'])
