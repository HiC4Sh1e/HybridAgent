"""Generate per-run and per-rubric tables, change histories and offline reports."""
import csv, json, io, sys
from pathlib import Path
from collections import Counter
from lab import read,_write,check,require
from evaluate import evaluate
from cycle import cycle
from html import escape
from textwrap import dedent

HERE=Path(__file__).resolve().parent
OUT=HERE/'report'
names={'free':'自由审查','base':'现行版','q':'仅改题面','s':'仅改方法','joint':'联合候选'}
status={'verified':'已复现','seen':'仅定位','miss':'漏检','silent':'未核验','alarm':'误报','cleared':'正确确认'}
columns=['轮次','实验组','场景族','重复','票号','匿名答卷','项目','类型','严重性','合同判据','触发','预期','实际','判定','对应发现','裁判理由','所属题目']
def csvfile(name, rows):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f).writerows(rows)
def aggregate(roots):
    OUT.mkdir(exist_ok=True)
    rubric=[columns]
    extra=[["轮次","实验组","场景族","匿名答卷","发现","裁定","说明"]]
    scores=[["轮次","实验组","命中含静态","实证缺陷","缺陷机会","确认正确","正确机会","误报","待仲裁","新增真问题条目","探针运行成功","指导材料字符数"]]
    questions=[["轮次","题号","标题","现行题面","候选题面"]]
    exhibit=[]
    for root in roots:
        r=evaluate(root)
        require(read(root/'run/decision.json')==r,"decision changed")
        f=check(root)
        plan=f["plan"]
        rev=plan["revision"]
        binding=read(root/'run/bindings.json')['bindings']
        for k in names:
            a=r['summary'][k]
            scores.append([rev,names[k]]+[a[key] for key in ('detected','verified','opportunities','cleared','clean','fp','unknown','extra_true','replay','guide_chars')])
        for x,y in zip(*(read(root/'versions'/v/'references/questions.json') for v in ('base','joint'))):
            if x!=y:questions.append([rev,x["id"],x["title"],x["question"],y["question"]])
        for row in sorted(r['rows'],key=lambda x:(x['family'],x['rep'],list(names).index(x['arm']))):
            family=row['family']
            ticket=row['ticket']
            case=binding[ticket].split('/')[-1]
            g=read(root/'run/grades'/f'{family}.json')['cases'][case]
            items=read(root/'packs'/family/'private/truth.json')
            for item in items:
                result=g['labels'][item['id']]
                rubric.append([rev,names[row['arm']],family,row['rep'],ticket,case,item['id'],item['kind'],item['severity'],item['invariant'],item['trigger'],item['expected'],item['observed'],status[result['state']],result['claim'],result['why'],','.join(plan['topics'][family]) if row['arm']!='free' else '无'])
            for key,v in g['extra'].items():extra.append([rev,names[row['arm']],family,case,key,v['state'],v['why']])
        exhibit.append(dict(plan=plan,decision=r))
    csvfile('scores.csv',scores)
    csvfile('details.csv',rubric)
    csvfile('changes.csv',questions)
    csvfile('extras.csv',extra)
    history=cycle(roots)
    _write(OUT/'history.json',history)
    return exhibit,rubric[1:]
def pct(n):return f"{n*100:.1f}"
def table(r):
    out=['| 组别 | 缺陷复现 | 正确对照确认 | 未核验正确项 | 误报 | 额外发现条目 | 探针成功 | 指导字符 |',
         '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for k,name in names.items():
        a=r['summary'][k]
        out.append(f"| {name} | {a['verified']}/{a['opportunities']} | {a['cleared']}/{a['clean']} | {a['clean']-a['cleared']-a['alarm']} | {a['fp']} | {a['extra_true']} | {a['replay']} | {a['guide_chars']} |")
    return '\n'.join(out)
def section(arm):
    r=arm['decision'];p=arm['plan']
    pair=r['paired'];f=r['factors']
    warnings='、'.join(r['reasons']) or '需独立复验'
    return f"""**冻结假设**　{p['hypothesis']}

{table(r)}

主比较按场景族等权。联合候选相对现行版的实证召回差为 {pct(r['gain'])} 个百分点，按族重采样的描述性 95% 区间为 [{pct(pair['ci'][0])}, {pct(pair['ci'][1])}] 个百分点。胜、平、负为 {pair['wins']}、{pair['ties']}、{pair['losses']}，符号检验双侧 p={pair['p_sign']:.3f}。题面、方法、交互的探索性差值分别为 {pct(f['question'])}、{pct(f['skill'])}、{pct(f['interaction'])} 个百分点。

**看板决定**　{r['screen']}。{warnings}。"""

def website(md,exhibit,rows):
    from render import _report
    text,toc=_report(md)
    blocks=[]
    def scale(a,b):
        return '<td><b>'+f"{a}/{b}"+'</b><div class="rail"><i style="width:'+str(round(a*100/b,2))+'%"></i></div></td>'
    for ex in exhibit:
        s=ex['decision']['summary']
        tr=[]
        for a,name in names.items():
            r=s[a]
            tr.append('<tr><th>'+name+'</th>'+scale(r['verified'],r['opportunities'])+scale(r['cleared'],r['clean'])+'<td>'+str(r['fp'])+'</td></tr>')
        blocks.append('<section class="plot"><h3>'+ex['plan']['revision'].upper()+'　'+('首轮筛查' if len(blocks)==0 else '跨阶段迁移')+'</h3><table><tr><th>组别</th><th>缺陷复现</th><th>正常核验</th><th>误报</th></tr>'+''.join(tr)+'</table></section>')
    filters=[]
    for idx in [0,1,2,13]:
        options=''.join('<option>'+escape(s)+'</option>' for s in dict.fromkeys(r[idx] for r in rows))
        filters.append(f'<select aria-label="{columns[idx]}" data-n="{idx}"><option value="">全部{columns[idx]}</option>{options}</select>')
    detail=[]
    for r in rows:
        pieces=[f'<span>{escape(str(t))}</span>' for t in [r[0].upper(),r[1],r[2],r[6],r[13]]]
        detail.append('<details data-f="'+escape(json.dumps(r,ensure_ascii=False),quote=True)+'"><summary>'+' '.join(pieces)+'</summary><div class="inner">'+''.join('<p><b>'+escape(columns[i])+'</b>　'+escape(str(r[i]))+'</p>' for i in (9,10,11,12,15,14,5,4,16))+'</div></details>')
    tpl=(HERE/'dashboard.html').read_text(encoding='utf-8')
    out=tpl.replace('<!--toc-->',toc).replace('<!--plots-->',''.join(blocks)).replace('<!--text-->',text).replace('<!--filters-->',''.join(filters)).replace('<!--items-->',''.join(detail))
    (OUT/'index.html').write_text(out,encoding='utf8',newline='\n')

def main():
    roots=[HERE,HERE.parent/'BenchRSI-r02']
    exhibit,rows=aggregate(roots)
    md=(HERE/'body.md').read_text(encoding="utf8")
    for i,x in enumerate(exhibit,1):md=md.replace(f"[[ROUND{i}]]",section(x))
    (OUT/'REPORT.md').write_text(md,encoding='utf8',newline='\n')
    website(md,exhibit,rows)
    print('Rebuilt',len(rows),'rubric decisions.')
if __name__=='__main__':main()
