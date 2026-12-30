"""Build the stage 5 offline report after readers.py grade and score.py."""
import csv
import json
import re
from statistics import median
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "report"
PAIRS = (("M3", "current"), ("M2", "prior"))
JUDGES = ("J4", "J3")
POINTS = ("XN", "XF", "YN", "YF")
FIELDS = {
    "mechanism": "方案", "model": "成本模型", "safety": "约束与风险",
    "verify": "验证", "future": "后续与回退", "policy": "策略参数",
    "equivalent": "同解", "feasible": "可行", "decision": "裁决", "probabilities": "概率", "why": "裁决理由",
    "bound": "估算依据与原始预测", "permit": "授权", "range": "预测范围（μs）",
    "reason": "理由", "falsifier": "可推翻判断的证据",
}


def num(value):
    return "—" if value in (None, "") else f"{float(value):,.6g}"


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


# Keep the stage 3 Markdown subset local so the generator only needs Python.
_INLINE = re.compile(r"`([^`]+)`|\[([^\]]+)\]\(([^)\s]+)\)|\*\*(.+?)\*\*")
_HEADING = re.compile(r"^(#{1,3})\s+(.+)$")
_DIVIDER = re.compile(r":?-+:?")


def _inline(source):
    """Escape HTML, allowing a small set of inline Markdown constructs."""
    parts = []
    pos = 0
    for match in _INLINE.finditer(source):
        parts.append(escape(source[pos:match.start()]))
        code, label, url, bold = match.groups()
        if code:
            parts.append(f"<code>{escape(code)}</code>")
        elif bold:
            parts.append(f"<strong>{escape(bold)}</strong>")
        elif url in ("index.html", "./index.html"):
            parts.append(f'<a href="#evidence">{escape(label)}</a>')
        elif not re.match(r"^(?:[a-z][\w+.-]*:|[/\\]{2})", url, re.I):
            parts.append(f'<a href="{escape(url)}" target="_blank" '
                         f'rel="noopener noreferrer">{escape(label)}</a>')
        else:
            parts.append(escape(label))
        pos = match.end()
    parts.append(escape(source[pos:]))
    return "".join(parts)


def _cells(line):
    # A pipe inside inline code or preceded by a backslash belongs to the cell.
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith(r"\|"):
        line = line[:-1]
    cells = [""]
    for item in re.findall(r"`[^`]*`|\\\||[^|`\\]+|.", line):
        if item == "|":
            cells.append("")
        else:
            cells[-1] += "|" if item == r"\|" else item
    return [cell.strip() for cell in cells]


def _report(markdown):
    lines = [line.strip() for line in markdown.splitlines()]
    out, toc, paragraph = [], [], []

    def flush():
        if paragraph:
            out.append("<p>" + _inline(" ".join(paragraph)) + "</p>")
            paragraph.clear()

    def table_row(line, tag):
        content = "".join(f"<{tag}>{_inline(cell)}</{tag}>" for cell in _cells(line))
        return f"<tr>{content}</tr>"

    i = 0
    while i < len(lines):
        line = lines[i]
        heading = _HEADING.match(line)
        if not line:
            flush()
        elif heading:
            flush()
            depth = len(heading[1])
            title = _inline(heading[2])
            anchor = f"section-{i}"
            if depth == 2:
                toc.append(f'<a href="#{anchor}">{escape(heading[2].replace("`", ""))}</a>')
            out.append(f'<h{depth} id="{anchor}">{title}</h{depth}>')
        elif line.startswith("- "):
            flush()
            out.append("<ul>")
            while i < len(lines) and lines[i].startswith("- "):
                out.append(f"<li>{_inline(lines[i][2:])}</li>")
                i += 1
            out.append("</ul>")
            continue
        elif ("|" in line and i + 1 < len(lines) and "|" in lines[i + 1] and
              all(_DIVIDER.fullmatch(cell) for cell in _cells(lines[i + 1]))):
            flush()
            out.append('<div class="table-wrap"><table><thead>' + table_row(line, "th")
                       + "</thead><tbody>")
            i += 2
            while i < len(lines) and "|" in lines[i]:
                out.append(table_row(lines[i], "td"))
                i += 1
            out.append("</tbody></table></div>")
            continue
        else:
            paragraph.append(line)
        i += 1
    flush()
    if not any(line.startswith("# ") for line in lines):
        out.insert(0, "<h1>评测报告</h1>")
    return "\n".join(out), "\n".join(toc)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def index(name, *keys):
    with (REPORT / f"{name}.csv").open(encoding="utf-8-sig", newline="") as file:
        return {tuple(row[k] for k in keys): row for row in csv.DictReader(file)}


def table(caption, head, rows):
    top = "".join(f'<th scope="col">{h}</th>' for h in head)
    body = "".join(
        f'<tr><th scope="row">{row[0]}</th>' + "".join(f"<td>{v}</td>" for v in row[1:]) + "</tr>"
        for row in rows
    )
    return (f'<div class="table-wrap"><table class="compare"><caption>{caption}</caption>'
            f'<thead><tr>{top}</tr></thead><tbody>{body}</tbody></table></div>')


def label(value):
    return {"tie": "等价", "uncertain": "未定"}.get(value, escape(value))


def interval(stats):
    lo, hi = stats["ci"]
    return f"[{lo:.2%}, {hi:.2%}]"


def measured(trial):
    rows = []
    for mode, title in (("N", "常规 N"), ("F", "强制 F")):
        s = trial[mode]
        rows.append([title, num(s["x"]), num(s["y"]), f'{s["delta"]:+.2%}', interval(s),
                     f'{s["noise"]:.2%}', label(s["label"]), num(s["base"]), num(s["anchor"])])
    isolated = table("隔离实测与原语价格 · μs",
                     ["档位", "X", "Y", "X 优势", "95% 区间", "AA 噪声", "判定", "原语基价", "同窗原语"], rows)
    rows = []
    for pair, group in PAIRS:
        result = trial["outcomes"][group]
        stats = result["stats"]
        ab = [f'{escape(result["sides"][s])} · {num(stats["values"][s])}' for s in "AB"]
        rows.append([f"P / {pair}", *ab, interval(stats), f'{stats["noise"]:.2%}', label(result["actual"])])
    return isolated + table("部署策略实测 · 0.7 N + 0.3 F，μs / 次",
                            ["组别", "A 案", "B 案", "A 优势 95% 区间", "AA 噪声", "判定"], rows)


def predictions(n, trial, estimates):
    actual = [trial[mode][arm.lower()] for arm, mode in POINTS]
    rows = [["实测中位数", "—", *map(num, actual)]]
    for pair, _ in PAIRS:
        for judge in JUDGES:
            for method, title in (("static", "静态"), ("live", "同窗")):
                values = []
                for i, (arm, mode) in enumerate(POINTS):
                    p = estimates[str(n), pair, judge, method, arm, mode]
                    if float(p["actual"]) != actual[i]:
                        raise ValueError(f"第 {n} 题的实测与 forecasts.csv 不一致")
                    values.append(f'{num(p["estimate"])} <small>{float(p["ape"]):.2f}%</small>')
                rows.append([f"{pair} · {judge}", title, *values])
    return table("逐档预测 · μs / 次，小字为绝对百分比误差", ["组别 · 评审", "预测", *POINTS], rows)


def designs(n, contract, grades):
    marks, papers = [], []
    for role in ("P", "M2", "M3"):
        score = next(r for r in grades[role]["rows"] if r["n"] == n)
        comments = []
        # Reader copies preserve every submitted field with independent blind IDs.
        paper = None
        for row in score["readers"]:
            reader, key, bits = row["reader"], row["key"], row["bits"]
            copy = read(ROOT / "readers" / reader / (key + ".json"))
            if copy["task"] != contract["task"] or (paper is not None and paper != copy["paper"]):
                raise ValueError(f"第 {n} 题 {role} 的两份盲稿不匹配")
            paper = copy["paper"]
            who = escape(f"{reader} · {key}")
            marks.append([role, who, *bits, sum(bits[3:5]), sum(bits)])
            comments.append(f'<p><b>{who}　{sum(bits)} / 6</b>{escape(row["basis"])}</p>')
        if len(comments) != 2:
            raise ValueError(f"第 {n} 题 {role} 需要两份盲核")
        p = paper["policy"]
        papers.append(f"""<details><summary>{role}　N 走 {escape(p['regular'])}，F 走 {escape(p['exception'])}
          <small>风险均分 {score['risk']:g} / 2　总均分 {sum(score['avg']):g} / 6</small></summary>
          <article>{fields(paper)}<h5>双人评分依据</h5>{''.join(comments)}</article></details>""")
    return (table("设计盲核 · 每项 0 或 1 分", ["方案", "读者 · 卷号", "F", "T", "D", "C1", "C2", "V", "C1+C2", "总分"],
                  marks) + "".join(papers))


def reviews(n, trial, votes):
    key = f"r{n:03}"
    rows, papers = [], []
    for pair, group in PAIRS:
        result = trial["outcomes"][group]
        folder = ROOT / ("study/rounds" if group == "current" else "cross") / key
        articles = []
        for judge in JUDGES:
            path = folder / "review" if judge == "J4" else ROOT / "shadow" / key / group
            verdict = read(path / "verdict.json")
            vote = votes[str(n), pair, judge]
            if vote["decision"] != verdict["decision"] or vote["observed"] != result["actual"]:
                raise ValueError(f"第 {n} 题 {pair} {judge} 与 judges.csv 不一致")
            sums = json.loads(verdict["bound"].rsplit("@cost", 1)[1])[2]
            rows.append([f"{pair} · {judge}", escape(vote["decision"]), num(sums[0]), num(sums[1]),
                         f'{int(vote["coverage"])} / 2', num(vote["brier"]), num(vote["count"]),
                         num(vote["boundary"]), num(vote["threshold"])])
            title = "主评" if judge == "J4" else "影子评审"
            articles.append(f"<article><h4>{judge} · {title}</h4>{fields(verdict)}</article>")
        sides = result["sides"]
        papers.append(f"""<details><summary>P / {pair}　A 为 {escape(sides['A'])}，B 为 {escape(sides['B'])}
           <small>J4 与 J3 评审原文</small></summary><div class="pair">{''.join(articles)}</div></details>""")
    return (table("合并预测与独立复核 · 耗时及临界值单位为 μs",
                  ["组别 · 评审", "裁决", "A 预测", "B 预测", "区间覆盖", "Brier", "计数", "临界值", "复算值"],
                  rows) + "".join(papers))


def dossier(n, contract, trial, grades, estimates, votes):
    outcomes = "　".join(f'{pair} 组 {label(trial["outcomes"][group]["actual"])}' for pair, group in PAIRS)
    return f"""
<details id="r{n:03}">
<summary>{n:02}　{escape(contract['title'])}<small>{outcomes}</small></summary>
<div class="case">
<p class="task">{escape(contract['task'])}</p>
<div class="checks"><p><b>C1</b>{escape(contract['c1'])}</p><p><b>C2</b>{escape(contract['c2'])}</p></div>
<h3>实测与预测</h3>{measured(trial)}{predictions(n, trial, estimates)}
<h3>设计原文与双人评分</h3>{designs(n, contract, grades)}
<h3>两组评审与复核</h3>
<p><b>独立算量题</b>{escape(contract['audit'])}　参考答案 {num(contract['key'])}。</p>
<p>临界值为保持 X 合并耗时不变、使 X 的对称优势达到 5% 时所需的 Y 强制档耗时。复算值使用各份评审的静态预测。</p>
{reviews(n, trial, votes)}
<a href="#r{n:03}">本题开头 ↑</a>　<a href="#evidence">案卷目录 ↑</a>
</div></details>"""


def calibration_chart(estimates):
    keys = [('static', '静态', '#466b86'), ('live', '同窗', '#007569'), ('lag', '延迟一组', '#89551c')]
    rows = []
    for i, name in enumerate(['前缀撤回','扇出准入','热点迁移','末包收缩','预算规划'], 1):
        cells = []
        for method, title, color in keys:
            values = [float(p['ape']) for p in estimates.values()
                      if p['task']==str(i) and p['method']==method and p['judge']=='J4']
            assert len(values)==8
            value = median(values)
            cells.append(f'<span class="bar"><i style="width:{100*value/25:.3f}%;background:{color}"></i>'
                         f'<b>{value:.2f}%</b></span>')
        rows.append([f'R{i}　{name}', *cells])
    return table("J4 逐题耗时预测误差中位数 · 同一刻度，越短越好",
                 ['五轮 CPU 实验', *(title for _,title,_ in keys)],rows)


def render(source, numbers=range(1, 6)):
    """Render in memory. A normal build requires all five completed trials."""
    body, toc = _report(source)
    grades = read(REPORT / "grades.json")
    trials = read(REPORT / "results.json")["trials"]
    estimates = index("forecasts", "task", "pair", "judge", "method", "arm", "case")
    body = body.replace('<p><strong>同窗的作用取决于预测目标。', calibration_chart(estimates)+'<p><strong>同窗的作用取决于预测目标。')
    votes = index("judges", "task", "pair", "judge")
    cases, jumps = [], []
    for n in numbers:
        c = read(ROOT / "contracts" / f"{n}.json")
        cases.append(dossier(n, c, trials[str(n)], grades, estimates, votes))
        jumps.append(f'<a href="#r{n:03}">{n:02}　{escape(c["title"])}</a>')
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>HybridInfer · 第五阶段实验报告与逐题案卷</title><style>{CSS}</style></head>
<body><header class="banner">HybridInfer　/　BenchRSI <span>第五阶段　·　单所有者 CPU</span></header>
<div class="wrap"><nav aria-label="报告目录"><a href="#evidence">逐题案卷 ↓</a>{toc}</nav>
<main>{body}
<section id="evidence"><h2>逐题案卷</h2>
<p>展开题目查看实测与预测，再展开方案或评审查看原文。M3 组与 M2 组共用 P，A、B 归属按各组独立标注。
J4 负责隔离许可，J3 只作预测。未定结果不计算 Brier 分数。</p>
<p>常规档 N 与强制档 F 分别占 70% 和 30%。耗时越低越好，正优势表示前者更快。
设计评分中的 F 指工作量与假设，T 指选择反转条件，D 指单因素归因，C1 和 C2 指题目预设风险，V 指失败后验证。</p>
<div class="jumps">{''.join(jumps)}</div>{''.join(cases)}</section></main></div></body></html>"""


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
.bar{display:flex;align-items:center;min-width:135px;position:relative;padding-right:60px;height:22px}
.bar i{height:10px;border-radius:2px}.bar b{position:absolute;right:0;font-weight:600}
.jumps{display:flex;gap:5px 20px;flex-wrap:wrap;font-size:14px}
details{border:1px solid #cbdfe1;border-radius:8px;margin:12px 0;scroll-margin-top:12px}
details:target{border-color:#006b63}
summary{padding:13px 16px;cursor:pointer;border-radius:7px;background:#f4f9fa;font-weight:600}
summary small{float:right;color:#145855}
summary:hover,details[open]>summary{background:#e0f2ef}
.case{padding:0 18px 16px;font-size:15px}.case b{margin-right:10px;color:#075953}
.task,.case article p{white-space:pre-wrap}
.checks{background:#f5f6f2;padding:6px 14px}.checks p{margin:4px 0}
.case details{margin:9px 0}
article{padding:5px 15px 12px;min-width:0}
article p{margin:8px 0}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
h4,h5{margin:12px 0 5px;color:#005951;font-size:16px}
h5{border-top:1px solid #cbdee1;padding-top:10px}
caption{font-weight:600;text-align:left;padding-bottom:8px}
.compare th,.compare td{text-align:right;white-space:nowrap}
.compare th:first-child{text-align:left;position:sticky;left:0;background:#eef4f6}
.compare small{display:inline-block;min-width:6em;color:#536979}
@media(max-width:1150px){
  .wrap{display:block;padding:12px}nav{position:static;display:flex;white-space:nowrap;margin-bottom:12px}
  main{padding:8px 18px 20px}.case{padding:0 12px 14px}
}
@media(max-width:900px){
  .pair{display:block}.compare small{display:block;min-width:0}
  summary small{float:none;display:block;margin:4px 0 0 18px}
}
@media(max-width:700px){
  .wrap{padding:6px}.banner{padding:12px;font-size:16px}.banner span{display:none}
  main{padding:6px 12px 16px}h1{font-size:22px}h2{font-size:19px}summary{padding:10px;font-size:15px}
  .case{padding:0 8px 12px}article{padding:10px}.compare{min-width:0;font-size:12px}.compare td,.compare th{padding:5px}
}
@media print{
  nav,.banner,.jumps,.case>a{display:none}.wrap,.pair{display:block}main{border:none;padding:0}
  details::details-content{content-visibility:visible}.table-wrap{overflow:visible}
  table{font-size:9pt}tr{break-inside:avoid}
}
"""


if __name__ == "__main__":
    html = render((REPORT / "REPORT.md").read_text(encoding="utf-8-sig"))
    (REPORT / "index.html").write_text(html, encoding="utf-8", newline="\n")
