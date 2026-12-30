"""Check all bindings and regenerate machine-readable evidence, offline."""
from prepare import *
from dispatch import _write
from measure import verify
from collections import defaultdict
from statistics import mean,median
import csv
dest=Path('report')
dest.mkdir(exist_ok=True)
def csvfile(name,items):
    with (dest/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerows(items)
def main():
    status=panel.status(study)
    assert status['rounds']==5 and not status['pending']
    data=[]
    metric=[['轮次','角色A','角色B','实测A','实测B','对称差A快%','下界%','上界%','噪声%','实测','新评选择','旧评选择','新Brier','旧Brier','执行秒']]
    obs=[['轮次','阶段','配对','标签','执行','计时','分项']]
    decisions=[['轮次','评审员','选择','P(A)','P(B)','P(tie)','实测','Brier','误选损失','区间A','区间B','覆盖A','覆盖B']]
    versions={}
    for part in ['ascend-serving-eval','ascend-design-review','ascend-bench-rsi']:
        one=tree(Path('old')/part)
        two=tree(Path('skills')/part)
        versions[part]={k:[one.get(k),two.get(k)] for k in sorted(set(one)|set(two)) if one.get(k)!=two.get(k)}
    assert list(versions["ascend-serving-eval"])==["SKILL.md","references/questions.json"]
    assert list(versions["ascend-design-review"])==["references/calibration.md"] and not versions["ascend-bench-rsi"]
    qfile='ascend-serving-eval/references/questions.json'
    qo,qn=[read(Path(j)/qfile) for j in ['old','skills']]
    assert len(qo)==len(qn)==70 and [a['id'] for a in qo]==[a['id'] for a in qn]
    delta=[[a['id'],a['question'],b['question']] for a,b in zip(qo,qn) if a!=b]
    assert len(delta)==5
    csvfile('questions',[['题号','原题','候选题'],*delta])
    for i in range(1,6):
        k=f'r{i:03}'
        d=study/'rounds'/k
        f,b,v,approval=gate.approved(d)
        z=verify(d)
        if i==5:
            before=sealed(Path('correction'),'before')
            assert z['outcome']=='both_invalid' and before['source_result']==sha(d/'result.json')
            assert all(sha(Path(p))==h for p,h in before['files'].items())
            original=d
            d=Path('correction/r005')
            z=verify(d)
            assert before['time']<=read(d/'evidence/source-log.json')['started']
            assert gate.approved(d)==gate.approved(original) and tree(d/'implementation')==tree(original/'implementation')
            assert read(original/'evidence/receipt.json')==read(d/'evidence/receipt.json')
        who={l:f['tickets'][b['sides'][l]]['arm'] for l in 'AB'}
        aux=Path('extra')/k
        rec=sealed(Path('records'),k)
        shadow=Path('shadow')/k
        assert tree(aux)==rec['held'] and tree(shadow)==rec['old']
        assert all(sha(shadow/p)==sha(d/'review'/p) for p in [*f['public'],'A.json','B.json'])
        assert tree(shadow/'rubric')==tree(Path('old/ascend-design-review'))
        assert f['reviewer']==tree(Path('skills/ascend-design-review')) and f['guided']==tree(Path('skills/ascend-serving-eval'))
        for packet,j in sealed(aux,'index').items():
            m=tree(Path('old/ascend-serving-eval'))
            if j['ver']=='method':m['SKILL.md']=f['guided']['SKILL.md']
            assert tree(aux/packet/'guide')==m
            assert all(sha(aux/packet/p)==val for p,val in f['public'].items())
            assert sha(aux/packet/'instructions.md')==f['instructions']
        log=read(d/'evidence/source-log.json')
        assert f['at']<=b['at']<=approval['at']<=log['started'] and rec['at']<=log['started']
        assert log['archive']==sha(Path('source.zip')) and log['contract']==sealed(Path('hidden'),str(i))
        assert log['contract']['plan']==sha(Path('plan.md')) and log['contract']['task']==f['public']
        for path,h in log['scripts'].items():
            file=Path('run_r1.py') if i==1 and path=='run.py' else Path(path)
            assert sha(file)==h,(file,h)
        runner=read(d/'evidence/runner.json')
        assert log['outcomes']==runner['outcomes']
        assert [{k:t[k] for k in ('pair','label','id','value','workload')} for t in log['observations'] if t['phase']=='formal']==runner['samples']
        for t in log['observations']:
            obs.append([k,t['phase'],t['pair'],t['label'],t['who'],t['value'],json.dumps(t['detail'],ensure_ascii=False)])
        stat=z['stats']
        values=stat['values'] if stat else {'A':None,'B':None}
        diff=200*(values['B']-values['A'])/sum(values.values()) if stat else None
        ci=[100*t for t in stat['ci']] if stat else [None,None]
        sec=log['finished']-log['started']
        segment=dict(k=k,who=who,measured=z['outcome'],unit=f['config']['unit'],values=values,diff=diff,ci=ci,seconds=sec,noise=stat and 100*stat['noise'],checks=log['outcomes'])
        for role,doc in [('new',v),('old',read(shadow/'verdict.json'))]:
            decision=doc['decision']
            pred=doc['probabilities']
            real=z['outcome']
            bs=sum((p-int(label==real))**2 for label,p in pred.items()) if real in pred else None
            rg=values[decision]/min(values.values())-1 if stat and decision in 'AB' else None
            ranges=[doc['plans'][label]['range'] for label in 'AB']
            coverage=[None if not r or not stat else r[0]<=values[label]<=r[1] for label,r in zip('AB',ranges)]
            segment[role]=dict(decision=decision,bs=bs,regret=rg,coverage=coverage,prob=pred)
            decisions.append([k,role,decision,pred['A'],pred['B'],pred['tie'],real,bs,rg,*ranges,*coverage])
        assert segment['new']['bs']==z['brier']
        metric.append([k,who['A'],who['B'],values['A'],values['B'],diff,*ci,segment['noise'],z['outcome'],segment['new']['decision'],segment['old']['decision'],segment['new']['bs'],segment['old']['bs'],sec])
        data.append(segment)
    csvfile("metrics",metric);csvfile("reviewers",decisions);csvfile("observations",obs)
    _write(dest/'results.json',dict(status=status,trials=data,versions=versions))
    print('verified',len(data),status['state'],len(obs)-1,'observations')
    for row in metric[1:]:print(*[round(x,5) if isinstance(x,float) else x for x in row])
def grades():
    rows=[['轮次','材料','读者','盲号','固定与增长','反转条件','单变量','风险1','风险2','复验','说明','数字质疑']]
    groups=defaultdict(list)
    for u in ['u11','u12','u41','u42']:
        d=Path('readers')/u
        rec=sealed(Path('records'),u)
        items=tree(d)
        items.pop('scores.json')
        assert items==rec['tree']
        scores=read(d/'scores.json')
        assert set(scores)==set(rec['mapping'])
        for name,ref in rec['mapping'].items():
            assert sha(Path(ref['path']))==ref['hash']
            assert read(d/(name+'.json'))['paper']==read(ref['path'])
            z=scores[name]
            bits=z['bits']
            assert len(bits)==6 and set(bits)<={0,1} and z['basis']
            k=ref['k'];arm=ref['role']
            groups[k,arm].append(bits)
            rows.append([k,arm,u,name,*bits,z['basis'],z['error']])
    assert len(groups)==20 and all(len(v)==2 for v in groups.values())
    points={k:[mean(z) for z in zip(*v)] for k,v in groups.items()}
    agreement=[sum(a[i]==b[i] for a,b in groups.values()) for i in range(6)]
    csvfile('readers',rows)
    print('agreement',agreement,sum(agreement))
    sums=[]
    for arm in ['plain','old','method','guided']:
        sub=[points[f'r{n:03}',arm] for n in range(1,6)]
        cols=list(map(sum,zip(*sub)))
        details=[[sum(x[:3]),sum(x[3:5]),x[5]] for x in sub]
        print(arm,cols,sum(cols),details)
        sums.append(dict(arm=arm,byitem=cols,detail=details,sum=sum(cols)))
    _write(dest/'scores.json',dict(groups=sums,agreement=agreement))
if __name__=='__main__':main();grades()
