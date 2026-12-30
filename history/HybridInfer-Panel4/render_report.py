"""Build report/index.html after summarize.py and grade.py. No web dependencies."""
import csv
import json
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "report"
sys.path.insert(0, str(ROOT.parent / "HybridInfer-Panel3"))
from render import _report
sys.path.pop(0)

JUDGES = ("J0", "J2", "J3")
TABS = (("main", "主评", "P / M2"), ("versions", "版本", "M0 / M1 / M2"),
        ("judges", "盲评", "J0 / J2 / J3"))
FIELDS = {
    "mechanism": "方案", "model": "成本模型", "safety": "约束与风险",
    "verify": "验证", "future": "后续与回退", "policy": "策略参数",
    "decision": "裁决", "probabilities": "概率", "why": "裁决理由",
    "bound": "估算依据与原始预测", "permit": "授权", "range": "预测范围（μs）",
    "reason": "理由", "falsifier": "可推翻判断的证据",
}


def num(value):
    return "—" if value is None else f"{value:,.6g}"


def fields(doc):
    """Keep every submitted field, including any additional structured values."""
    parts = []
    for key in dict.fromkeys([*FIELDS, *doc]):
        if key not in doc:
            continue
        value = doc[key]
        if key == "plans":
            for side in "AB":
                parts.append(f'<h5>{side} 案</h5>{fields(value[side])}')
            continue
        if not isinstance(value, str):
            value = json.dumps(value, ensure_ascii=False)
        parts.append(f'<p><b>{escape(FIELDS.get(key, key))}</b>{escape(value)}</p>')
    return "".join(parts)


def marks(rows, count):
    if len(rows) != 2 or any(len(r["bits"]) != count for r in rows):
        raise ValueError(f"Expected two independent scores with {count} items")
    parts = []
    for row in rows:
        parts.append(
            f'<section class="mark"><h5>{escape(row["reader"])} · {escape(row["key"])}'
            f'　{escape(row["total"])}/{count}　<code>{escape(row["bits"])}</code></h5>'
            f'<p><b>评分依据</b>{escape(row["basis"])}</p>'
            f'<p class="objection"><b>异议</b>{escape(row["error"] or "无")}</p></section>'
        )
    return "".join(parts)


def paper(role, doc, rows, label):
    count = 3 if role in JUDGES else 6
    mean = sum(int(r["total"]) for r in rows) / 2
    return (
        f'<article class="{role}"><header><h4>{role} · {escape(label)}</h4>'
        f'<span>两人均分 {mean:g} / {count}</span></header>'
        f'{fields(doc)}{marks(rows, count)}</article>'
    )


def comparison(caption, rows):
    parts = [f'<div class="table-wrap"><table class="compare"><caption>{caption}</caption>'
             '<thead><tr><th>项目</th><th>对照值</th>'
             + "".join(f'<th>{j} 预测</th>' for j in JUDGES) + '</tr></thead><tbody>']
    for label, actual, estimates, weighted in rows:
        cls = ' class="weighted"' if weighted else ''
        parts.append(f'<tr{cls}><th scope="row">{label}</th><td>{num(actual)}</td>')
        for est in estimates:
            error = "—" if not actual else f"{100 * abs(est - actual) / actual:,.2f}%"
            parts.append(f'<td>{num(est)} <small>{error}</small></td>')
        parts.append('</tr>')
    return "".join(parts) + '</tbody></table></div>'


def forecasts(contract, arms, measured, bins, costs):
    rows = []
    for i, side in enumerate("AB"):
        for cell in range(1, 5):
            label = f'{side} · 第 {cell} 档　{cell * 10}%'
            rows.append((label, bins.get((side, cell)), [costs[j][i][cell-1] for j in JUDGES], False))
        rows.append((f'{side} · {arms[side]} 加权', measured[side], [costs[j][2][i] for j in JUDGES], True))
    audit = [(f'第 {i+1} 问', x, [costs[j][3][i] for j in JUDGES], False)
             for i, x in enumerate(contract["answer"])]
    return (
        '<p>预测值旁的小字为绝对百分比误差。分档对照值取实测中位数，加权行取正式计时结果。'
        '缺少有效实测时用「—」表示。</p>'
        + comparison("逐档预测与实测 · μs / 次，越低越好", rows)
        + f'<p><b>独立算量复核题</b>{escape(contract["audit"])}</p>'
        + comparison("算量预测与标准答案 · 单位见题目", audit)
    )


def case(contract, trial, docs, grades, bins, costs):
    key, a, b, _, outcome, av, bv = trial[:7]
    n = int(key[1:])
    arms, measured = {"A": a, "B": b}, {"A": av, "B": bv}
    labels = {role: f'{s} 案 · ' + (f'{num(measured[s])} μs' if measured[s] is not None else '无有效计时')
              for s, role in arms.items()}
    labels.update({j: f'裁决 {docs[j]["decision"]}' for j in JUDGES})
    cards = "".join(
        paper(role, docs[role], [r for r in grades if r["version"] == role],
              labels.get(role, "未计时"))
        for role in ("P", "M0", "M1", "M2", *JUDGES)
    )
    tabs = "".join(
        f'<input type="radio" class="{tab}" name="{key}" id="{key}-{tab}"'
        f'{" checked" if i == 0 else ""}><label for="{key}-{tab}">{title} <span>{roles}</span></label>'
        for i, (tab, title, roles) in enumerate(TABS)
    )
    return f"""
<details id="{key}">
<summary><span>{n:02}</span> {escape(contract["title"])}<small>A · {a}　B · {b}　结果 {escape(outcome or "—")}</small></summary>
<div class="case">
  <p class="task">{escape(contract["task"])}</p>
  <div class="checks"><p><b>C1</b>{escape(contract["c1"])}</p><p><b>C2</b>{escape(contract["c2"])}</p></div>
  <div class="switch" role="radiogroup" aria-label="第 {n} 题对照组">{tabs}
    <div class="forecast">{forecasts(contract, arms, measured, bins, costs)}</div>
    <div class="papers">{cards}</div>
  </div>
  <a href="#{key}">本题开头 ↑</a>　<a href="#evidence">案卷目录 ↑</a>
</div></details>"""


def build():
    # Only load campaign dependencies when reading a completed study.
    from readers import papers
    from campaign import read, predictions
    md = (REPORT / "REPORT.md").read_text(encoding="utf-8-sig")
    body, toc = _report(md)
    body = body.replace('href="index.html" target="_blank"','href="#evidence"')
    records = read(REPORT / "records.json")
    with (REPORT / "grades.csv").open(encoding="utf-8-sig", newline="") as stream:
        grades = list(csv.DictReader(stream))
    trials = {row[0]: row for row in records["trials"]}
    cases, jumps = [], []
    for n in range(1, 6):
        key = f"r{n:03}"
        contract = read(ROOT / "contracts" / f"{n}.json")
        jumps.append(f'<a href="#{key}">{n:02}　{escape(contract["title"])}</a>')
        docs = {role: read(path) for role, path in papers(n).items()}
        scores = [r for r in grades if r["task"] == str(n)]
        bins = {(r["side"], r["cell"]): r["x"] for r in records["bins"] if r["task"] == key}
        costs = {j: predictions(docs[j]) for j in JUDGES}
        cases.append(case(contract, trials[key], docs, scores, bins, costs))
    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>HybridInfer · 第四阶段评测与逐题案卷</title><style>{CSS}</style></head>
<body><header class="banner">HybridInfer　/　BenchRSI <span>第四阶段　·　CPU</span></header>
<div class="wrap"><nav aria-label="目录"><a href="#evidence">逐题案卷 ↓</a>{toc}</nav>
<main>{body}
<section id="evidence"><h2>逐题案卷</h2>
<p>展开题目可切换主评两案、三版设计和三份盲评。每份原文后附两位读者的逐项评分、依据与异议。
专家方案有六项，评审意见有三项。选择「盲评」可核对四档预测和算量复核题。</p>
<div class="jumps">{''.join(jumps)}</div>
{''.join(cases)}</section></main></div></body></html>"""
    (REPORT / "index.html").write_text(html, encoding="utf-8", newline="\n")


CSS = """
*{box-sizing:border-box}
body{margin:0;color:#19364a;background:#f4f7f8;font:16px/1.8 "Segoe UI","Microsoft YaHei",sans-serif}
.banner{background:#112f44;color:white;padding:16px 5vw;font-size:19px;font-weight:600}
.banner span{color:#9ee1d1;float:right;font-size:14px;padding-top:5px}
.wrap{display:grid;grid-template-columns:205px minmax(0,1fr);gap:24px;max-width:1570px;margin:auto;padding:24px}
nav{position:sticky;top:20px;align-self:start;max-height:93vh;overflow:auto;font-size:14px}
nav a{display:block;text-decoration:none;color:#244462;padding:8px 12px;border-left:3px solid #cadce3}
nav a:first-child,nav a:hover{background:#e0f2ef;border-color:#007469;color:#045f59}
main{background:white;border:1px solid #dfe7ea;border-radius:10px;padding:12px 30px 32px;overflow-wrap:anywhere}
a,strong{color:#00675f;text-underline-offset:4px}
h1,h2,h3,h4,h5{line-height:1.45}
h1{font-size:28px}h2{font-size:22px;border-top:1px solid #d7e3e7;padding-top:22px;margin-top:32px}
li{margin:6px 0}
.table-wrap{overflow:auto;margin:14px 0 20px}
table{width:100%;min-width:590px;border-collapse:collapse;font-size:14px;line-height:1.6;font-variant-numeric:tabular-nums}
th,td{text-align:left;padding:8px;border:1px solid #dae5ea}
thead th{background:#e7f0f5;white-space:nowrap}tr:nth-child(even){background:#f8fafb}
.jumps{display:flex;gap:5px 20px;flex-wrap:wrap;font-size:14px}
details{border:1px solid #cbdfe1;border-radius:8px;margin:12px 0;scroll-margin-top:12px}
details:target{border-color:#006b63}
summary{padding:13px 16px;cursor:pointer;border-radius:7px;background:#f4f9fa;font-weight:600}
summary span{color:#007166;padding:0 8px}summary small{float:right;color:#145855}
summary:hover,details[open] summary{background:#e0f2ef}
.case{padding:0 18px 16px;font-size:15px}.case b{margin-right:10px;color:#075953}
.task,.case article p{white-space:pre-wrap}
.checks{background:#f5f6f2;padding:6px 14px}.checks p,.mark p{margin:4px 0}
.switch{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:18px 0;position:relative}
input{position:absolute;opacity:0;width:1px;height:1px}
label{display:block;text-align:center;border:1px solid #adc1cc;border-radius:6px;cursor:pointer;padding:8px 0;font-weight:600}
label:hover{background:#f0f6f8}label span{font-size:13px;margin-left:6px}
input:checked+label{background:#006b63;color:white;border-color:#006b63}
input:focus-visible+label{outline:3px solid #ce7312;outline-offset:2px}
.papers,.forecast{grid-column:1/-1;min-width:0}
.papers{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.main:checked~.papers{grid-template-columns:repeat(2,minmax(0,1fr))}
.forecast,article{display:none}
.main:checked~.papers :is(.P,.M2),.versions:checked~.papers :is(.M0,.M1,.M2),
.judges:checked~.papers :is(.J0,.J2,.J3),.judges:checked~.forecast{display:block}
article{padding:16px;background:#f4f7fa;border-radius:7px;min-width:0}
article header{border-bottom:2px solid #9bbdbb;padding-bottom:8px;color:#0c5552}
h4{margin:0;font-size:17px}h5{margin:12px 0 4px;font-size:14px}article p{margin:10px 0}
.mark{padding:10px 12px;background:white;margin-top:10px;font-size:14px}
.mark h5{margin-top:0}.mark code{letter-spacing:2px}.objection b{color:#8e4511}
caption{font-weight:600;text-align:left;padding-bottom:8px}
.compare th,.compare td{text-align:right;white-space:nowrap}
.compare th:first-child{text-align:left;position:sticky;left:0;background:#eef4f6}
.compare small{display:inline-block;min-width:6em;color:#536979}
.compare .weighted>*{background:#e1f3ed!important;font-weight:600;color:#0a5650}
@media(max-width:1150px){
  .wrap{display:block;padding:12px}nav{position:static;display:flex;white-space:nowrap;margin-bottom:12px}
  main{padding:8px 18px 20px}.case{padding:0 12px 14px}
}
@media(max-width:900px){
  .papers{grid-template-columns:1fr}label span{display:block;margin:0}
  .compare small{display:block;min-width:0}
}
@media(max-width:700px){
  .wrap{padding:6px}.banner{padding:12px;font-size:16px}.banner span{display:none}
  main{padding:6px 12px 16px}h1{font-size:22px}h2{font-size:19px}summary{padding:10px;font-size:15px}
  summary small{float:none;display:block;margin:4px 0 0 18px}
  .main:checked~.papers{grid-template-columns:1fr}.switch{gap:5px}.case{padding:0 8px 12px}
  label span{font-size:11px}article{padding:12px}.compare{min-width:0;font-size:12px}.compare td,.compare th{padding:5px}
}
@media print{
  nav,.banner,.switch label,.case>a{display:none}.wrap,.switch,.switch .papers{display:block!important}
  .forecast,article{display:block!important}main{border:none;padding:0}tr,.mark{break-inside:avoid}
}
"""

if __name__ == "__main__":
    build()
