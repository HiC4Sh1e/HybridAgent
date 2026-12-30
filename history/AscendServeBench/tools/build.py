"""Build offline reviewer and agent editions from one question bank, standard library only."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import re
import sys
from collections import Counter

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from html_report import build

GROUPS = {"A":8, "B":14, "R":12, "P":10, "G":10, "S":10, "E":6}
REQUIRED = {"B07","B10","R01","R02","R03"}
FIELDS = {"id":"编号","category":"分类","priority":"重要性","required":"每轮必答","title":"标题",
          "when":"场景","question":"问题","intent":"引导意图","verify":"核验方法",
          "level":"首版设计验证","validation":"验证情况"}
def read_json(path):
    def distinct(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError(f"duplicate key in {path}")
        return dict(pairs)
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=distinct)

def require(test, message):
    if not test:
        raise ValueError(message)

def rows():
    bank = read_json(ROOT / "ascend-serving-eval/references/questions.json")
    rubric = read_json(HERE / "rubrics.json")
    status = read_json(HERE / "validation.json")
    field = read_json(HERE / "field-review.json")
    require(set(field)=={x["id"] for x in bank},"field coverage")
    expected = [f"{key}{n:02d}" for key, size in GROUPS.items() for n in range(1,size+1)]
    require([q["id"] for q in bank] == expected, "IDs or order")
    require(set(rubric) == set(expected), "review notes")
    require({q["id"] for q in bank if q["required"]} == REQUIRED, "required topics")
    require(Counter(q["priority"] for q in bank)=={"P0":31,"P1":34,"P2":5}, "priorities")
    require(len(set(q["question"] for q in bank)) == len(expected), "duplicate")
    evidence = {}
    for level, items in status.items():
        for key, text in items.items():
            require(key not in evidence and key in expected, key)
            evidence[key] = (level, text)
    result = []
    for q in bank:
        i = q["id"]
        require(set(q)=={"id","title","category","priority","question","when","required"}, i)
        require(type(q["required"]) == bool and (not q["required"] or q["priority"]=="P0"), i)
        require(not re.search(r"vllm|sglang|deepinfer|hybridinfer|tpot41|agentx|https?://|\.git\b",
                              json.dumps(q,ensure_ascii=False),flags=re.I), f"external target in {i}")
        level, detail = evidence.get(i, ("题面审阅","已审阅场景、引导方向与判据，尚无独立试答或实测。待按本题核验方法补证。"))
        entry=field[i]
        detail=detail.replace("尚无独立试答或实测。待按本题核验方法补证。","首版设计时未单独试答。")
        detail+="　HybridInfer 首版实评（"+entry["verdict"]+"）　"+entry["note"]
        if entry["revised"]:
            detail+="　本版已改题。前述记录沿用原判据。"
        row = dict(q, **rubric[i],level=level,validation=detail)
        require(set(row)==set(FIELDS) and all(isinstance(v,str) and v.strip() for k,v in row.items()
                                             if k!="required"), i)
        result.append(row)
    return result

def markdown(items, overview=None):
    if overview is None:
        out=["# 昇腾推理服务场景题", "每轮回答五道必答题。可以有依据地不采用某个方案，证据不足时写明受阻。按目标负载深入其他问题。给出可被推翻的判断、观测与证据、剩余风险和重开条件。"]
    else:
        out=[overview.strip(), "## 09　逐题评审手册","重要性评估的是场景风险。每题的验证情况只描述本题已有的试用或证据，不能用作目标服务的通过证明。"]
    previous = ""
    for r in items:
        if previous != r["category"]:
            previous = r["category"]
            out.append("## " + r["id"][0] + "　" + previous)
        out.extend([f"### {r['id']}　{r['title']}　{r['priority']}" + ("　每轮必答" if r["required"] else ""),
                    "**适用情形**　"+r["when"],"**问题**　"+r["question"]])
        if overview is not None:
            out.extend(["**引导意图**　"+r["intent"],"**核验方法**　"+r["verify"],
                        f"**验证情况 · {r['level']}**　{r['validation']}"])
    return "\n\n".join(out)+"\n"

def products():
    items=rows()
    overview=(HERE/"overview.md").read_text(encoding="utf-8")
    buffer=io.StringIO(newline="")
    writer=csv.DictWriter(buffer,fieldnames=list(FIELDS),lineterminator="\r\n")
    writer.writerow(FIELDS)
    for r in items:
        writer.writerow(dict(r, required="是" if r["required"] else "否"))
    return {
        "AscendServeBench.html":build(items,overview).replace("验证程度","首版设计验证"),
        "AscendServeBench.md":markdown(items,overview),
        "questions-only.md":markdown(items),
        "review.csv":"\ufeff"+buffer.getvalue()
    }

if __name__ == "__main__":
    for filename, value in products().items():
        (ROOT/filename).write_bytes(value.encode("utf-8"))
        print(filename,len(value))
