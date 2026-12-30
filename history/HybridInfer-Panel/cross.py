"""Cross-check the re-blinded G3 review without changing the sealed rounds."""
from pathlib import Path
import json,csv
from collections import Counter
base=Path(__file__).resolve().parent
def read(file):
    return json.loads((base/file).read_text(encoding="utf-8-sig"))
idx=read("independent-map.json")
second=read("independent/g3.json")
results={x['round']:x for x in read('report/results.json')['rounds']}
first=read("process.json")
expected={f"study/rounds/{r}/review/{s}.json" for r in results for s in "AB"}
assert len(second)==len(idx)==10 and idx.keys()==second.keys() and set(idx.values())==expected
rows=[]
for code,rel in idx.items():
    original=base/rel
    packet=base/'independent'/code
    assert (packet/'proposal.json').read_bytes()==original.read_bytes()
    assert (packet/'task.md').read_bytes()==(original.parent/'task.md').read_bytes()
    n,s=Path(rel).parts[2],original.stem
    arm='guided' if s==results[n]['guided'] else 'plain'
    value=second[code]
    assert value["score"] in (1,0) and value["reason"].strip()
    rows.append((n,arm,code,first[n][s][2],value["score"],value["reason"]))
with (base/'report/second-review.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f)
    w.writerow(['轮次','组别','复核匿名号','G3初评','G3复核','复核说明'])
    w.writerows(sorted(rows))
print('G3 agreement',sum(r[3]==r[4] for r in rows),len(rows))
for arm in ['guided','plain']:
    print(arm,[sum(r[i] for r in rows if r[1]==arm) for i in [3,4]])
print('disagreements',[(r[0],r[1],r[2]) for r in rows if r[3]!=r[4]])
