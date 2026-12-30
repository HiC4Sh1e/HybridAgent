from summarize import *
from render import _report
from html import escape as esc
import re
base=dest
md=(base/'REPORT.md').read_text(encoding='utf8')
for link in re.findall(r'\]\(([^)]+)\)',md):assert (base/link).is_file(),link
body,toc=_report(md)
cards=[]
all_scores=list(csv.DictReader((dest/'grades.csv').open(encoding='utf-8-sig')))
def fmt(doc,pairs):
    return ''.join('<p><strong>'+title+'</strong>　'+esc(doc[k])+'</p>' for k,title in pairs)
for z in read('report/results.json')['trials']:
    k=z['k']; n=int(k[1:])
    d=study/'rounds'/k
    m={arm:side for side,arm in z['arms'].items()}
    u='u11' if n<=2 else ('u31' if n<=4 else 'u51')
    docs={x['role']:read(x['path']) for x in sealed(Path('records'),u)['mapping'].values() if x['k']==k}
    def grade(arm):
        scores=[x for x in all_scores if x['round']==k and x['version']==arm]
        return ''.join('<p><b>复核 '+str(j+1)+'　'+x['bits']+'</b>　'+esc(x['evidence'])+' '+esc(str(x['objection'] or ''))+'</p>' for j,x in enumerate(scores))
    def paper(arm):
        title={'P':'P 基础专家','O0':'O0 旧方法原题','O1':'O1 旧方法加追问','M0':'M0 基线','M1':'M1 新方法加追问'}[arm]
        title+=(' · '+m[arm]) if arm in m else ' · 未实施'
        return '<div><b class="card-title">'+title+'</b>'+fmt(docs[arm],[('mechanism','方案'),('model','量化'),('safety','约束'),('verify','验证'),('future','回退')])+grade(arm)+'</div>'
    def review(side):
        v=docs[side]
        t={'J0':'J0 原版','J1':'J1 上轮','J2':'J2 本轮'}[side]
        prob=' / '.join(str(v['probabilities'][i]) for i in ['A','B','tie'])
        return '<div><b class="card-title">'+t+' · '+v['decision']+'</b><p>预测 A / B / 接近　'+prob+'</p>'+fmt(v,[('bound','估算'),('why','裁决')])+''.join('<p><b>'+s+'　'+str(doc['range'])+'</b>　'+esc(doc['reason'])+'</p><p>'+esc(doc['falsifier'])+'</p>' for s,doc in v['plans'].items())+grade(side)+'</div>'
    title,task=(d/'public/task.md').read_text(encoding='utf8').strip().split('\n',1)
    tabs=[('主评两案',paper('M0')+paper('P')),('旧方法下追问',paper('O0')+paper('O1')),('新方法下追问',paper('M0')+paper('M1')),('三版评审',review('J0')+review('J1')+review('J2'))]
    nav=''.join(f'<button data-page="{i}" aria-pressed="{str(i==0).lower()}">{t}</button>' for i,(t,_) in enumerate(tabs))
    panes=''.join('<section class="tabbody" '+('hidden' if i else '')+'><div class="ab">'+v+'</div></section>' for i,(_,v) in enumerate(tabs))
    cards.append(f'<details><summary>R{n}　{esc(title.strip("# "))}</summary><div class="paper"><p class="task">{esc(task.strip())}</p><p>专家评分按 F、T、D、C1、C2、V 顺序，评审按 K1 到 K4 顺序，各项为 0 或 1。</p>{nav}{panes}</div></details>')
cards.append("""<script>document.querySelectorAll('details').forEach(d=>d.querySelectorAll('button').forEach(b=>b.onclick=()=>{d.querySelectorAll('button').forEach(t=>t.setAttribute('aria-pressed',String(t===b)));d.querySelectorAll('.tabbody').forEach((p,i)=>p.hidden=i!==Number(b.dataset.page));}));</script>""")
page="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>HybridInfer · 第三阶段五轮对照</title><style>
*{box-sizing:border-box}body{margin:0;background:#f1f5f8;color:#192e46;font:16px/1.85 "Segoe UI","Microsoft YaHei",sans-serif}header{background:#102a41;color:#fff;padding:18px 5vw;font-size:19px}header span{color:#b6e6da;margin-left:24px;font-size:14px}
.wrap{max-width:1410px;display:grid;grid-template-columns:222px minmax(0,1fr);gap:24px;margin:auto;padding:26px 18px}aside{overflow:auto;max-height:94vh;position:sticky;top:20px;align-self:start;font-size:14px}
aside a{display:block;padding:9px;border-left:3px solid #c3d9e0;text-decoration:none;color:#244462}aside a:hover{background:#d9edef}aside a:last-child{border-color:#038470}main{background:white;border:1px solid #d5e4e7;border-radius:12px;padding:20px 36px;min-width:0}a,strong{color:#006d67;text-underline-offset:4px}h1{font-size:28px;line-height:1.4}h2{font-size:22px;border-top:1px solid #d5e4e7;padding-top:20px;margin-top:32px}
.table-wrap{overflow:auto}table{width:100%;min-width:635px;border-collapse:collapse;font:14px/1.65 "Segoe UI","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}th{white-space:nowrap}td,th{text-align:left;padding:8px;border:1px solid #d7e3eb}th{background:#e4eff4}tr:nth-child(even){background:#f6f9fb}p,li{overflow-wrap:anywhere}
details{border:1px solid #c8dee0;margin-top:10px;border-radius:7px;overflow:hidden}summary{cursor:pointer;font-weight:600;background:#f2f9f8;padding:10px 16px}summary span{color:#006d67;margin-left:20px;font-size:14px}details[open] summary{background:#d9f3eb}.paper{padding:10px 18px;font-size:14px}.ab{display:grid;grid-template-columns:1fr 1fr;gap:18px}.ab div{padding:14px;background:#f3f7fa}.ab p{margin:7px 0}li{margin:7px 0}
@media(max-width:990px){.wrap{display:block;padding:8px}aside{display:none}main{padding:16px}}@media(max-width:740px){header span{display:none}.ab{display:block}summary span{display:block}h1{font-size:22px}}
@media print{aside,header{display:none}.wrap{display:block}main{border:none}tr{break-inside:avoid}}
button{margin:8px 5px 6px 0;padding:9px 12px;border:1px solid #9cafbb;background:#f6f9fa;border-radius:6px;color:#174760;cursor:pointer}button[aria-pressed=true]{color:#fff;background:#006d67}.tabbody[hidden]{display:none}.ab div{min-width:0}.card-title{font-size:17px;color:#0f5264}.ab{margin-bottom:16px}.task{padding:16px;background:#f4f4ed;white-space:pre-line}summary{font-size:15px} .ab>div:nth-child(3){grid-column:1/-1;background:#ecf8f4} @media print{.tabbody[hidden]{display:block}} </style><header>HybridInfer　/　BenchRSI <span>第三阶段 · 三 Agent 盲评　·　CPU　·　49f7d15</span></header>
<div class="wrap"><aside>TOC<a href="#evidence">逐案设计与裁决</a></aside>
<main>BODY<section id="evidence"><h2>逐案设计与裁决</h2>点击查看各题的五份原始设计、两次独立评分和三份评审意见。下方可切换对比组。CARDS</section></main></div></html>"""
(base/'index.html').write_text(page.replace('TOC',toc).replace('BODY',body).replace('CARDS',''.join(cards)),encoding='utf8',newline='\n')
