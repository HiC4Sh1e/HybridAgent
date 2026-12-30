from pathlib import Path
from render import _report
import json,re
base=Path(__file__).resolve().parents[1]/'report'
src=(base/'REPORT.md').read_text(encoding='utf8')
for link in re.findall(r'\]\(([^)]+)\)',src):
    assert (base/link).exists(),link
body,toc=_report(src)
stats=json.loads((base/'summary.json').read_text(encoding='utf8'))
blocks=[]
for key,title,margin,step,cap in [('host','主机页表 · CPU 实测',3,0.1,10),('index','索引路由 · 八卡历史回放',.3,.01,1)]:
    data=stats[key]['observations']
    lo,hi=[x*100 for x in data['ci']]
    noise=100*(data['noise'] or 0)
    blocks.append(f"""<section data-lo="{lo}" data-hi="{hi}" data-noise="{noise}"><b>{title}</b><p>95% 差值区间　{lo:+.3f}% 至 {hi:+.3f}%</p>
    <label>等价门槛　±<strong>{margin}%</strong><input aria-label="{title}" type="range" min="0" step="{step}" max="{cap}" value="{margin}"></label>
    <output></output></section>""")
page="""<!doctype html><html lang="zh-CN"><meta charset=utf-8><meta name="viewport" content="width=device-width, initial-scale=1">
<title>BenchRSI · 双专家与昇腾评审</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f1f5f8;color:#162f42;font:16px/1.82 "Segoe UI","Microsoft YaHei",sans-serif}
header{background:#102b3d;color:white;padding:16px max(3vw,calc((100% - 1280px)/2));font-weight:600;font-size:21px}header span{font-size:14px;color:#b3dcd9;margin-left:24px}
.wrap{display:grid;grid-template-columns:228px minmax(0,1fr);gap:24px;margin:auto;max-width:1310px;padding:25px 16px}
aside{align-self:start;position:sticky;top:25px}a{color:#00645f;text-underline-offset:4px}aside a{display:block;border-left:3px solid #9cbec8;padding:8px 10px;text-decoration:none;font-size:14px;color:#243e52}aside a:hover{background:#e1efee}
main{background:white;border:1px solid #d9e3ea;padding:22px 34px;border-radius:12px;min-width:0}h1{font-size:28px;line-height:1.4}h2{font-size:21px;margin-top:34px;border-top:1px solid #d6e5ea;padding-top:22px}
strong{color:#006a5b}.table-wrap{overflow:auto}table{border-collapse:collapse;font-size:14px;min-width:580px;width:100%}td,th{padding:8px;border:1px solid #d5e2e7;text-align:left}th{background:#e6f0f4}tr:nth-child(even){background:#f6fafb}
p,li{overflow-wrap:anywhere}li{margin-bottom:8px}.boxes{display:grid;gap:12px;grid-template-columns:1fr 1fr}section{border:1px solid #bad9d3;background:#f2faf9;padding:14px 20px;border-radius:8px;font-size:14px}
input{display:block;width:100%;margin:10px 0;accent-color:#08736a}output{font-size:18px;font-weight:600;color:#125779}button{padding:5px 12px;background:white;color:#06495a;border:1px solid #81b6c7;border-radius:5px;cursor:pointer}
.note{font-size:14px;color:#516576}.note button{margin-left:8px}section p{margin:4px 0}
@media(max-width:990px){.wrap{display:block;padding:8px}aside{display:none}main{padding:16px}}@media(max-width:650px){.boxes{grid-template-columns:1fr}h1{font-size:23px}header span{display:none}}
@media print{aside,header,.boxes,.note{display:none}.wrap{display:block}main{border:none}}
</style><header>BenchRSI <span>升腾推理服务评测　/　设计、评审与实证</span></header>
<div class="wrap"><aside>TOC</aside><main>BODY</main></div>
<script>
const cards=[...document.querySelectorAll('section')];
function update(s){
 const v=+s.querySelector('input').value,lo=+s.dataset.lo,hi=+s.dataset.hi,d=Math.max(v,+s.dataset.noise);
 s.querySelector('strong').textContent=v.toFixed(2)+'%';
 s.querySelector('output').textContent=lo>d?'高级专家更快':hi < -d?'普通专家更快':lo>=-v&&hi<=v?'实质接近，可接受':'证据不足，保留未定';
}
cards.forEach(s=>{s.oninput=()=>update(s);update(s)});
document.querySelector('button').onclick=()=>cards.forEach(s=>{const el=s.querySelector('input');el.value=el.defaultValue;update(s)})
</script></html>""".replace('升腾','昇腾')
part='<div class="boxes">'+''.join(blocks)+'</div><p class="note">拖动门槛观察判定变化。正差有利于高级专家，方向胜出仍需超过噪声保护值。仅作敏感性分析，原判定不变。<button>恢复默认</button></p>'
i=body.index('<h2')
(base/'index.html').write_text(page.replace('TOC',toc).replace('BODY',body[:i]+part+body[i:]),encoding='utf8',newline='\n')
