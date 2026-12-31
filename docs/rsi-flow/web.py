"""Assemble a self-contained interactive viewer using the exact exported SVG."""
from pathlib import Path
import json
from make import out, nodes, edges
from catalog import C
assert set(C)==set(nodes)
for key,n in nodes.items():
    C[key].update(name=n['name'],repo=n['title'],kind=n['kind'],mode=n['mode'])
    C[key]['inputs']=[[e['src'],e['title']] for e in edges if e['dst']==key]
    C[key]['outputs']=[[e['dst'],e['title']] for e in edges if e['src']==key]
print('Source references',sum(len(n['links']) for n in C.values()))
tpl=(out.parent/'viewer.html').read_text(encoding='utf8')
html=tpl.replace('@@SVG@@',(out/'RSI.svg').read_text(encoding='utf8')).replace('@@INDEX@@',json.dumps(C,ensure_ascii=False).replace('</','<\\/'))
(out/'RSI.html').write_text(html,encoding='utf8',newline='\n')

# GitHub displays Markdown inline, while the interactive HTML is a download.
lines = ["# 模块输入输出与源码索引", "",
         "[返回流程图](README.md) · [下载交互版](https://github.com/HiC4Sh1e/HybridAgent/raw/refs/heads/main/docs/rsi-flow/out/RSI.html)", "",
         "以下说明和流程图来自同一份数据。编号 1.1 至 1.7 表示处理过程，D1 至 D4 表示留存数据。", ""]
for key in ("p1","p2","p3","p4","p5","p6","p7","guide","permit","records","result","demand","ref","impl","env"):
    item = C[key]
    lines.extend([f"## {item['repo']} · {item['name']}", "", item["lead"], ""])
    for direction, title in (("inputs","输入来自"),("outputs","输出送往")):
        if item[direction]:
            parts = [(C[node]["repo"] if C[node]["kind"] == "entity" else C[node]["name"]) + "（" + edge + "）" for node,edge in item[direction]]
            lines.append(f"- **{title}**　" + "、".join(parts))
    lines.extend(["", "| 模块或环节 | 处理与交付 |", "|---|---|"])
    for label, description in item["rows"]:
        lines.append(f"| {label} | {description} |")
    lines.extend(["", item["note"], "", " · ".join(f"[{label}]({url})" for label,url in item["links"]), ""])
(out.parent/"MODULES.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
