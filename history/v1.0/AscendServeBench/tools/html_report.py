"""Render the AscendServeBench question library and report as a standalone HTML file."""

from collections import Counter
from html import escape
import re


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
        elif (re.match(r"^https?://", url, re.I) or
              not re.match(r"^(?:[a-z][\w+.-]*:|[/\\]{2})", url, re.I)):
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


def _options(values):
    return "".join(f'<option value="{escape(v)}">{escape(v)}</option>' for v in values)


def _card(row):
    r = {key: escape(value) for key, value in row.items() if isinstance(value, str)}
    required = row.get("required") is True
    badge = '<span class="required-badge">必答</span>' if required else ""
    notes = "".join(f'<dt>{label}</dt><dd class="{key}">{r[key]}</dd>' for key, label in (
        ("when", "适用情形"), ("intent", "考察意图"),
        ("verify", "核验方法"), ("validation", "验证记录")))
    return f"""
    <article class="card" data-category="{r['category']}" data-priority="{r['priority']}"
             data-level="{r['level']}" data-required="{str(required).lower()}">
      <header>
        <label><input type="checkbox" aria-label="选择 {r['id']}"><b>{r['id']}</b></label>
        {badge}
        <span class="priority">{r['priority']}</span>
        <span class="category">{r['category']}</span>
        <button class="copy" aria-label="复制 {r['id']} 题面"><svg aria-hidden="true">
          <use href="#copy-icon"/></svg>复制题面</button>
      </header>
      <h2>{r['title']}</h2>
      <p class="question">{r['question']}</p>
      <details>
        <summary>场景与评审要点<span class="level">{r['level']}</span></summary>
        <dl>{notes}</dl>
      </details>
    </article>"""


def build(rows, report_md) -> str:
    """Render plain-text rows with an optional boolean required flag and a Markdown report."""
    categories = Counter(row["category"] for row in rows)
    required_count = sum(row.get("required") is True for row in rows)
    levels = list(dict.fromkeys(row["level"] for row in rows))
    priorities = sorted({row["priority"] for row in rows})
    report, toc = _report(report_md)
    buttons = "".join(
        f'<button data-filter="{escape(c)}" aria-pressed="false">{escape(c)}<b>{n}</b></button>'
        for c, n in categories.items())
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'">
<title>AscendServeBench · 评测题库与报告</title>
<style>{_CSS}</style>
</head>
<body>
<svg width="0" height="0" aria-hidden="true" style="position:absolute">
  <symbol id="copy-icon" viewBox="0 0 20 20">
    <rect x="7" y="7" width="10" height="11" rx="1.5"/>
    <path d="M13 4V3a1 1 0 0 0-1-1H4a1 1 0 0 0-1 1v9a1 1 0 0 0 1 1h1"/>
  </symbol>
</svg>
<header class="mast"><div class="wrap">
  <a class="brand" href="#library"><svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true">
    <rect width="30" height="30" rx="7" fill="#0a3946"/>
    <path d="M4 23 13 6h4L8 23Z M12 23l6-11 2 4-4 7Z" fill="#fff"/>
    <path d="M20 23l3-6 3 6Z" fill="#59dac6"/>
  </svg>AscendServeBench</a>
  <nav aria-label="页面"><a href="#library">评测题库</a><a href="#report">评测报告</a></nav>
  <button id="print" title="打印当前页面，题库按筛选结果打印并展开评审要点">打印</button>
</div></header>
<main class="wrap">
  <section id="library">
    <aside class="categories" aria-label="分类筛选">
      <h2>题目分类</h2>
      <button data-filter="" aria-pressed="true">全部分类<b>{len(rows)}</b></button>
      {buttons}
    </aside>
    <div class="body">
      <div class="title">
        <h1 id="heading">全部分类</h1>
        <span id="count" role="status">共 {len(rows)} 题</span>
        <label class="required-filter"{'' if required_count else ' hidden'}>
          <input id="required-only" type="checkbox">只看必答<span id="required-count">{required_count}</span>
        </label>
        <button id="export" class="primary" disabled title="导出所有已选题目的题号、标题、适用情形和问题">导出已选题目</button>
      </div>
      <div class="filters">
        <label class="search"><svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.5" cy="8.5" r="6"/>
          <path d="m13 13 5 5"/></svg><input id="keyword" type="search" aria-label="关键词"
          placeholder="搜索题号、题面或评审要点"></label>
        <select id="category" aria-label="题目分类"><option value="">全部分类</option>{_options(categories)}</select>
        <select id="priority" aria-label="优先级"><option value="">全部优先级</option>{_options(priorities)}</select>
        <select id="level" aria-label="验证程度"><option value="">全部验证程度</option>{_options(levels)}</select>
        <button id="reset">重置筛选</button>
      </div>
      <div class="tools">
        <label><input id="all" type="checkbox">全选当前结果</label>
        <button id="clear" hidden>清空已选</button><span id="outside" hidden></span>
        <button id="expand">展开全部评审要点</button>
      </div>
      <div id="cards">{''.join(_card(row) for row in rows)}</div>
      <p id="empty" hidden>没有匹配的题目，请调整关键词或重置筛选。</p>
    </div>
  </section>
  <section id="report" hidden>
    <aside><h2>报告目录</h2><a href="#report">报告首页</a>{toc}</aside>
    <article class="body prose">{report}</article>
  </section>
</main>
<div id="notice" role="status"></div>
<script>{_SCRIPT}</script>
</body></html>"""


_CSS = """
:root{--ink:#172e3d;--muted:#516677;--line:#dae3e9;--accent:#006d65;--tint:#e0f2ef;--paper:#f4f7f9;
  font:14px/1.65 "Segoe UI","PingFang SC","Microsoft YaHei",system-ui,sans-serif;color:var(--ink);
  background:var(--paper);accent-color:var(--accent);scroll-padding-top:84px}
*{box-sizing:border-box}
[hidden]{display:none!important}
body,h1,h2,p,dl,dd{margin:0}
body{overflow-wrap:anywhere}
a{color:inherit;text-decoration:none}
h1,h2,h3{line-height:1.45;font-weight:650}
h1{font-size:23px}
button,select,input{font:inherit;color:inherit;min-width:0}
button,select,summary,label,input[type=checkbox]{cursor:pointer}
button{border:0;background:none;padding:5px 9px;border-radius:6px;white-space:nowrap}
button:hover:not(:disabled),aside a:hover,nav a:hover{background:var(--tint);color:var(--accent)}
button:disabled{cursor:default;opacity:.52}
:focus-visible{outline:2px solid #16887b;outline-offset:3px}
input[type=checkbox]{height:16px;width:16px;flex-shrink:0;margin:0}
label,button,.mast .wrap,.brand,nav,.title,.tools,.card header{display:flex;align-items:center;gap:9px}
button{justify-content:center}
.wrap{max-width:1340px;margin:auto;padding:0 32px}
.mast{background:#fff;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:2}
.mast .wrap{height:64px}
.brand{font-size:19px;font-weight:700;letter-spacing:-.5px}
nav{margin-left:36px;height:100%}
nav a{display:grid;place-items:center;height:100%;padding:0 16px;font-weight:600;font-size:15px;
  color:var(--muted);border-bottom:3px solid transparent;padding-top:3px}
nav a[aria-current]{border-color:var(--accent);color:var(--accent)}
#print{margin-left:auto;border:1px solid var(--line);padding:4px 16px}
section{display:grid;grid-template-columns:238px minmax(0,1fr);gap:32px;align-items:start;margin:26px 0 64px}
aside{position:sticky;top:90px;max-height:calc(100vh - 114px);overflow:auto}
aside h2{color:var(--muted);font-size:13px;letter-spacing:1px;padding:8px 12px 12px}
aside button,aside a{display:flex;width:100%;align-items:center;justify-content:space-between;
  white-space:normal;text-align:left;padding:10px 12px;border-radius:7px;margin-bottom:2px}
aside b{font-size:13px;font-weight:500;color:var(--muted);font-variant-numeric:tabular-nums}
aside [aria-pressed=true],aside a[aria-current]{background:var(--tint);color:var(--accent);font-weight:650}
aside [aria-pressed=true] b{color:inherit}
.title{gap:14px;margin-bottom:17px;flex-wrap:wrap}
#count,.tools,.level,.category{font-size:13px;color:var(--muted)}
.required-filter{padding:5px 10px;background:#fff5f4;border:1px solid #f3babd;border-radius:6px;
  color:#9d2436;font-weight:600;accent-color:#a42338;white-space:nowrap;gap:7px}
.required-filter:has(:checked){background:#fce2e4;border-color:#a42338}
#required-count{font-variant-numeric:tabular-nums}
.primary,#expand,.copy{margin-left:auto}
.primary{background:var(--accent);color:#fff;font-weight:600;padding:7px 14px}
.primary:hover:not(:disabled){background:#00554e;color:white}
.filters{display:grid;grid-template-columns:minmax(0,1fr) auto auto auto;gap:10px}
#category{display:none}
select,.search input{background:#fff;height:40px;width:100%;border-radius:7px;
  border:1px solid #cbd7de;padding:0 10px}
.search{position:relative;cursor:text}
.search input{padding-left:38px}
.search svg,.copy svg{fill:none;stroke:currentColor;stroke-width:1.65;stroke-linecap:round;width:16px;height:16px}
.search svg{position:absolute;left:13px;color:var(--muted);width:18px;height:18px}
.tools{padding:9px 10px 9px 21px}
.card,.prose,#empty{background:#fff;border:1px solid var(--line);border-radius:10px}
.card{padding:13px 20px;margin-bottom:12px}
.card:has(input:checked){border-color:#41998f}
.card[data-required=true]{border-left:4px solid #a42338;padding-left:17px}
.required-badge{font-size:12px;font-weight:650;border-radius:4px;padding:0 6px;background:#a42338;color:white}
.card header{gap:12px}
.card b,.priority,code{font-family:Consolas,"SFMono-Regular",monospace}
.card b{font-size:15px;letter-spacing:.4px}
.priority{font-size:12px;font-weight:700;border-radius:4px;padding:0 6px;color:#435973;background:#e9eef4}
[data-priority=P0] .priority{color:#983b22;background:#fcebe6}
[data-priority=P1] .priority{color:#8a580a;background:#fff2d7}
.copy{color:var(--accent);font-size:13px;flex-shrink:0;margin-right:-7px;gap:5px}
.card h2{font-size:17px;margin:5px 0}
.question,dd{white-space:pre-wrap}
.question{font-size:15px;line-height:1.78;color:#243d4b}
summary{font-size:13px;color:var(--accent);padding:10px 0 1px;font-weight:550}
.level{float:right;font-weight:400}
dl{display:grid;grid-template-columns:5em 1fr;gap:8px 12px;background:var(--paper);padding:14px 16px;
  border-radius:6px;margin:10px 0 3px;line-height:1.75}
dt{font-weight:600;color:var(--muted)}
#empty{text-align:center;padding:48px 16px;color:var(--muted)}
#notice{position:fixed;bottom:26px;left:50%;transform:translateX(-50%);max-width:94%;
  border-radius:7px;background:#163541;color:white;padding:9px 18px;z-index:3}
#notice:empty{display:none}
.prose{padding:30px 36px;font-size:15px;line-height:1.85}
.prose h1{font-size:26px;margin-bottom:16px}
.prose h2{font-size:21px;margin:30px 0 13px;padding-top:24px;border-top:1px solid var(--line)}
.prose h3{font-size:17px;margin:21px 0 8px}
.prose ul{padding-left:1.45em}
.prose li::marker{color:var(--accent)}
.prose li,.prose p{margin-bottom:.55em}
.prose a{color:var(--accent);text-decoration:underline;text-underline-offset:3px}
code{font-size:.93em;background:#edf2f5;color:#20566a;padding:.1em .3em;border-radius:4px}
.table-wrap{overflow-x:auto;margin:16px 0}
table{width:100%;border-collapse:collapse;font-size:14px;line-height:1.65}
th,td{padding:9px 11px;border:1px solid var(--line);text-align:left;vertical-align:top}
th{background:#edf4f5;white-space:nowrap}
tbody tr:nth-child(even){background:#f8fafb}
@media(max-width:1020px){
  .wrap{padding:0 22px}
  section{display:block;margin-top:19px}
  aside{display:none}
  .filters{grid-template-columns:minmax(0,1fr) minmax(110px,22%) auto auto auto}
  #category{display:block}
}
@media(max-width:760px){
  :root{scroll-padding-top:99px}
  .wrap{padding:0 14px}
  .mast .wrap{height:auto;flex-wrap:wrap;gap:2px;padding-top:10px}
  .brand{font-size:17px}
  nav{order:3;margin:2px 0 0;width:100%;height:39px}
  nav a{flex:1;font-size:14px}
  h1,.prose h1{font-size:20px}
  .title{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px;margin-bottom:10px}
  #count{justify-self:end}
  .required-filter{justify-self:start;font-size:13px}
  .required-filter[hidden]+.primary{grid-column:2}
  .primary{font-size:13px;padding:6px 9px}
  .filters{grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}
  .search{grid-column:1/-1}
  .search input{font-size:16px}
  .tools{padding:6px 0 6px 13px;gap:2px;flex-wrap:wrap}
  .tools button{padding:6px 4px}
  #outside{order:1;flex-basis:100%;padding-bottom:4px}
  .card,.prose{padding:12px}
  .card[data-required=true]{padding-left:9px}
  .card header{gap:6px;flex-wrap:wrap}
  .card h2,.prose h3{font-size:16px}
  dl{display:block;padding:10px 12px}
  dt:not(:first-child){margin-top:8px}
  .prose h2{font-size:18px}
  table{min-width:520px}
}
@media(max-width:550px){
  .category{order:1;flex-basis:100%}
  .card header{row-gap:0}
}
@page{margin:15mm}
@media print{
  :root{font-size:10pt;background:white;color:black}
  .mast{position:static}
  .mast .wrap{height:auto;padding-bottom:8pt}
  .wrap,.prose,.card{padding:0}
  aside,nav,button,input,.filters,.tools,.required-filter,#notice{display:none!important}
  .required-badge{background:white;color:#701424;border:1px solid currentColor}
  section{display:block;margin:12pt 0}
  .card,.prose{border:none}
  .card{border-bottom:1px solid var(--line);border-radius:0;padding-bottom:8pt;break-inside:avoid}
  h1,h2,h3{break-after:avoid}
  .question,.prose{font-size:10.5pt}
  .table-wrap{overflow:visible}
  table{min-width:0;font-size:9pt}
  th,td{white-space:normal;padding:4pt}
  tr{break-inside:avoid}
}
"""


_SCRIPT = r"""
'use strict';
const el = id => document.getElementById(id);
const categories = document.querySelectorAll('[data-filter]');
const filters = ['priority', 'level'];
const items = Array.from(document.querySelectorAll('.card'), card => ({
  card,
  box: card.querySelector('input'),
  required: card.dataset.required === 'true',
  question: card.querySelector('.question'),
  notes: card.querySelector('details'),
  text: Array.from(card.querySelectorAll('b,span,h2,p,dd'), n => n.textContent).join(' ').toLowerCase()
}));
let visible = items;

function showView() {
  const anchor = location.hash.slice(1);
  const section = /^section-\d+$/.test(anchor) && el(anchor);
  const reporting = !!section || anchor === 'report';
  el('library').hidden = reporting;
  el('report').hidden = !reporting;
  const view = reporting ? '#report' : '#library';
  document.querySelectorAll('nav a,#report aside a').forEach(link => {
    const target = link.closest('nav') ? view : location.hash;
    if (link.hash === target) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  });
  if (section) section.scrollIntoView();
  else window.scrollTo(0, 0);
}

function updateSelection() {
  const count = items.filter(item => item.box.checked).length;
  const shown = visible.filter(item => item.box.checked).length;
  el('all').disabled = !visible.length;
  el('all').indeterminate = shown > 0 && shown < visible.length;
  el('all').checked = shown > 0 && shown === visible.length;
  el('export').disabled = !count;
  el('export').textContent = '导出已选题目' + (count ? ' (' + count + ')' : '');
  el('clear').hidden = !count;
  el('outside').hidden = count === shown;
  el('outside').textContent = '当前结果外已选 ' + (count - shown) + ' 题，将一并导出';
}

function updateExpand() {
  el('expand').disabled = !visible.length;
  el('expand').textContent = (visible.some(item => !item.notes.open) ? '展开' : '收起') + '全部评审要点';
}

function filter() {
  const words = el('keyword').value.toLowerCase().trim().split(/\s+/);
  const category = el('category').value;
  const onlyRequired = el('required-only').checked;
  const counts = new Map();
  let requiredCount = 0;
  visible = items.filter(({card, text, required}) => {
    const matches = filters.every(k => !el(k).value || el(k).value === card.dataset[k])
      && words.every(word => text.includes(word));
    const inCategory = !category || category === card.dataset.category;
    if (matches && inCategory && required) requiredCount++;
    const eligible = matches && (!onlyRequired || required);
    if (eligible) {
      for (const key of ['', card.dataset.category]) counts.set(key, (counts.get(key) || 0) + 1);
    }
    card.hidden = !eligible || !inCategory;
    return !card.hidden;
  });
  categories.forEach(btn => {
    btn.setAttribute('aria-pressed', String(btn.dataset.filter === category));
    btn.querySelector('b').textContent = counts.get(btn.dataset.filter) || 0;
  });
  el('required-count').textContent = requiredCount;
  el('heading').textContent = (category || '全部分类') + (onlyRequired ? ' · 必答题' : '');
  el('count').textContent = (visible.length === items.length ? '共 ' : visible.length + ' / ') + items.length + ' 题';
  el('empty').hidden = !!visible.length;
  updateSelection();
  updateExpand();
}

let timeout;
function notify(message) {
  clearTimeout(timeout);
  el('notice').textContent = message;
  timeout = setTimeout(() => { el('notice').textContent = ''; }, 2400);
}

async function copy(question) {
  try {
    await navigator.clipboard.writeText(question.textContent);
  } catch {
    const selection = window.getSelection();
    selection.selectAllChildren(question);
    try {
      if (!document.execCommand('copy')) throw new Error();
      selection.removeAllRanges();
    } catch {
      notify('已选中题面，请使用系统复制功能');
      return;
    }
  }
  notify('已复制题面');
}

el('export').onclick = () => {
  const questions = items.filter(item => item.box.checked).map(({card, question}) => [
    card.querySelector('header b').textContent + '  ' + card.querySelector('h2').textContent,
    '【适用情形】' + card.querySelector('.when').textContent,
    '【问题】' + question.textContent
  ].join('\r\n'));
  const blob = new Blob(['\uFEFF', questions.join('\r\n\r\n')], {type:'text/plain;charset=utf-8'});
  const link = document.createElement('a');
  link.download = 'AscendServeBench-questions.txt';
  link.href = URL.createObjectURL(blob);
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 5000);
};
el('all').onchange = () => {
  visible.forEach(item => { item.box.checked = el('all').checked; });
  updateSelection();
};
el('clear').onclick = () => {
  items.forEach(item => { item.box.checked = false; });
  updateSelection();
};
el('expand').onclick = () => {
  const open = visible.some(item => !item.notes.open);
  visible.forEach(item => { item.notes.open = open; });
  updateExpand();
};
el('reset').onclick = () => {
  [...filters, 'category', 'keyword'].forEach(k => { el(k).value = ''; });
  el('required-only').checked = false;
  filter();
};
categories.forEach(button => {
  button.onclick = () => {
    el('category').value = button.dataset.filter;
    filter();
    window.scrollTo(0, 0);
  };
});
items.forEach(({card, box, question, notes}) => {
  box.onchange = updateSelection;
  notes.ontoggle = updateExpand;
  card.querySelector('.copy').onclick = () => copy(question);
});
[...filters, 'category', 'required-only'].forEach(key => { el(key).onchange = filter; });
el('keyword').oninput = filter;
el('print').onclick = () => window.print();
let reopened = [];
window.addEventListener('beforeprint', () => {
  if (el('library').hidden || reopened.length) return;
  reopened = visible.filter(item => !item.notes.open);
  reopened.forEach(item => { item.notes.open = true; });
});
window.addEventListener('afterprint', () => {
  reopened.forEach(item => { item.notes.open = false; });
  reopened = [];
});
window.addEventListener('hashchange', showView);
filter();
showView();
"""
