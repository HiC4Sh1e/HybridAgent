from pathlib import Path
import sys,html,re,json
from render import _report
base=Path(__file__).resolve().parent/'report'
data=json.loads((base/'results.json').read_text(encoding='utf8'))
md=(base/'REPORT.md').read_text(encoding='utf8')
for link in re.findall(r'\]\(([^)]+)\)',md):assert (base/link).exists(),link
body,toc=_report(md)
names=['前缀匹配','流式调度','长输出统计','热恢复','预填分块']
cards=[]
for n,z in enumerate(data['rounds']):
    d=base.parent/'study/rounds'/z['round']
    v=json.loads((d/'review/verdict.json').read_text(encoding='utf8'))
    low,hi=z['bounds']
    papers=[]
    for role,title in [('guided','高级专家'),('plain','普通专家')]:
        p=json.loads((d/'review'/(z[role]+'.json')).read_text(encoding='utf8'))
        papers.append('<div><b>'+title+' · '+z[role]+'</b>'+''.join('<p><strong>'+label+'</strong>　'+html.escape(p[k])+'</p>' for k,label in [('mechanism','方案'),('model','成本'),('verify','验证'),('safety','风险'),('future','回退')])+'</div>')
    fmt=lambda v:f'{v:.3f}'
    m=z['medians']
    data_tpl='<div class="ab">'+''.join(papers)+'</div><p><b>评审意见</b>　'+html.escape(v['why'])+'</p>'
    cards.append(f"""<details><summary>R{n+1}　{names[n]}　<span>{low:+.2f}% 至 {hi:+.2f}%</span></summary>
    <div class="paper"><p>原版 {fmt(m['base'])}　高级 {fmt(m[z['guided']])}　普通 {fmt(m[z['plain']])}　{z['unit']}</p>
    {data_tpl}</div></details>""")
page="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>HybridInfer · 五轮方案评测</title><style>
*{box-sizing:border-box}body{margin:0;background:#f1f5f8;color:#192e46;font:16px/1.85 "Segoe UI","Microsoft YaHei",sans-serif}header{background:#102a41;color:#fff;padding:18px 5vw;font-size:19px}header span{color:#b6e6da;margin-left:24px;font-size:14px}
.wrap{max-width:1410px;display:grid;grid-template-columns:222px minmax(0,1fr);gap:24px;margin:auto;padding:26px 18px}aside{position:sticky;top:20px;align-self:start;font-size:14px}
aside a{display:block;padding:9px;border-left:3px solid #c3d9e0;text-decoration:none;color:#244462}aside a:hover{background:#d9edef}aside a:last-child{border-color:#038470}main{background:white;border:1px solid #d5e4e7;border-radius:12px;padding:20px 36px;min-width:0}a,strong{color:#006d67;text-underline-offset:4px}h1{font-size:28px;line-height:1.4}h2{font-size:22px;border-top:1px solid #d5e4e7;padding-top:20px;margin-top:32px}
.table-wrap{overflow:auto}table{width:100%;min-width:610px;border-collapse:collapse;font:14px/1.65 "Segoe UI","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}td,th{text-align:left;padding:8px;border:1px solid #d7e3eb}th{background:#e4eff4}tr:nth-child(even){background:#f6f9fb}p,li{overflow-wrap:anywhere}
details{border:1px solid #c8dee0;margin-top:10px;border-radius:7px;overflow:hidden}summary{cursor:pointer;font-weight:600;background:#f2f9f8;padding:10px 16px}summary span{color:#006d67;margin-left:20px;font-size:14px}details[open] summary{background:#d9f3eb}.paper{padding:10px 18px;font-size:14px}.ab{display:grid;grid-template-columns:1fr 1fr;gap:18px}.ab div{padding:14px;background:#f3f7fa}.ab p{margin:7px 0}li{margin:7px 0}
@media(max-width:990px){.wrap{display:block;padding:8px}aside{display:none}main{padding:16px}}@media(max-width:740px){header span{display:none}.ab{display:block}summary span{display:block}h1{font-size:22px}}
@media print{aside,header{display:none}.wrap{display:block}main{border:none}tr{break-inside:avoid}}
</style><header>HybridInfer　/　BenchRSI <span>三 Agent 盲评　·　CPU　·　49f7d15</span></header>
<div class="wrap"><aside>TOC<a href="#evidence">逐案设计与裁决</a></aside>
<main>BODY<section id="evidence"><h2>逐案设计与裁决</h2>点击展开两位专家的原始方案、评审员理由与配对差异区间。正值有利于高级专家。CARDS</section></main></div></html>"""
(base/'index.html').write_text(page.replace('TOC',toc).replace('BODY',body).replace('CARDS',''.join(cards)),encoding='utf8',newline='\n')
