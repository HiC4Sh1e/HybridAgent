"""Reassemble offline review from the fixed v1 preregistration and the human decisions."""
import csv
from collections import Counter
from pathlib import Path
import sys, json, hashlib
sys.dont_write_bytecode=True
from html_report import build
root=Path(__file__).resolve().parent.parent
def read(p):return (root/p).read_text(encoding="utf-8-sig")
def load(p):return json.loads(read(p))
def save(p,s):(root/p).write_text(s,encoding='utf8',newline='\n')
plan=load("plan.json")
assert hashlib.sha256((root/'plan.json').read_bytes()).hexdigest() in read("preregistration.md")
original={r['id']:r for r in load("v1/references/questions.json")}
intents=load('tools/intent.json')
mapping={
    "AS":["AS.md","AS.txt","probe_as.py","cpu-suite-with-rsi.txt"],
    "B":["B.md","B.txt","probe_b.py"],
    "PG":["PG.md","PG.txt","probe_pg.py"],
    "RE":["RE.md","long-cases.csv","long-lanes.csv","stock-control.csv","performance.py","performance-sources.json"]}
rec={}
for name,files in mapping.items():
    for i,v in load("evidence/"+name+".json").items():
        assert i not in rec and i in original
        paths=files[:]
        if i.startswith("E"): paths=["RE.md","prior.json","updated.json","research.py","stock-control.csv"]
        if i in ("R05","R06","R07","R09","A08","B11","B13","S05","S06","S09","B04","B08"):
            paths.extend(["probe_host.py","probe-host.json"])
        if i in ("B03","B05","B09","A05","R10"):
            paths.extend(["order.txt","probe_order.py"])
        rec[i]={k:v[k] for k in ("observation","reason","reopen_when","status")}
        rec[i]['evidence']=["evidence/"+s for s in paths]
assert set(rec)==set(original)
labels={"pass":"研究判据通过","blocked":"证据不足","fail":"发现反例","skipped":"不适用"}
rows=[]
summary=[]
for row in plan["results"]:
    i=row["id"]
    row.update(rec[i])
    assert all(row[s].strip() for s in ["criterion","observation","reason","reopen_when"])
    for f in row["evidence"]: assert (root/f).stat().st_size>0
    status=labels[row["status"]]
    notes=row["observation"]+"　判定依据　"+row["reason"]+"　重开条件　"+row["reopen_when"]+"　材料　"+"、".join(row["evidence"])
    rows.append(dict(original[i],level=status,validation=notes,intent=intents[i],verify=row["criterion"]))
    summary.append([i,original[i]["category"],original[i]["priority"],"是" if original[i]["required"] else "否",original[i]["question"],status,row["criterion"],row["observation"],row["reason"],row["reopen_when"]," | ".join(row["evidence"])])
save("record.json",json.dumps(plan,indent=2,ensure_ascii=False)+"\n")
with (root/"assessment.csv").open("w",encoding="utf-8-sig",newline="") as f:
    csv.writer(f).writerows([["题号","领域","重要性","必答","原题","判定","预登记核验","实际观测","判断依据","重开条件","证据"]]+summary)
print(Counter(x["level"] for x in rows))
print(Counter(x["level"] for x in rows if x["priority"]=="P0"))
if not (root/"tools/report.md").exists():sys.exit()
report=read("tools/report.md")
cards=["## 附录　70 题判据与实证\n"]
for x in rows:
    i=x["id"]
    r=rec[i]
    if i.endswith("01"):cards.append("## "+i[0]+"　"+x["category"])
    cards.extend([f"### {i}　{x['title']} · {x['priority']} · {x['level']}",x['question'],
                  "**预登记核验**　"+x["verify"],"**观察**　"+r["observation"],"**判断**　"+r["reason"],
                  "**重开条件**　"+r["reopen_when"],"**复核材料**　"+"、".join(f"[{Path(f).name}]({f})" for f in r["evidence"])])
save("HybridInfer-Assessment.md",report.strip()+"\n\n"+"\n\n".join(cards)+"\n")
out=build(rows,report).replace("AscendServeBench · 评测题库与报告","HybridInfer · 独立评测")
out=out.replace("评测题库","逐题证据").replace("验证程度","判定结果").replace("验证记录","实际评审").replace("核验方法","预登记核验")
out=out.replace("const anchor = location.hash.slice(1);","const anchor = location.hash.slice(1) || 'report';")
out=out.replace("</style>",'.card[data-level="发现反例"] .level{color:#ae2929;font-weight:700}.card[data-level="研究判据通过"] .level{color:#00705d;font-weight:700} </style>')
save("HybridInfer-Assessment.html",out)
