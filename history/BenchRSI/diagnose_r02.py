"""Post-hoc R02 probe sensitivity, deliberately excluded from primary scores."""
from pathlib import Path
import sys
home=Path(__file__).resolve().parent
sys.path.insert(0,str(home/'ascend-bench-rsi/scripts'))
from sensitivity import run, require, read, _write, replay, repaired
import shutil,tempfile,ast,json,re
from lab import _digest

def check_repairs(root):
    for variant in ([], ['M1'], ['M2'], ['M1','M2']):
        with tempfile.TemporaryDirectory() as td:
            stage=Path(td)
            shutil.copytree(root/'packs/stream',stage,dirs_exist_ok=True)
            code=stage/'public/engine.py'
            code.write_text(repaired(code.read_text(encoding='utf8'),[change for k in variant for change in edits['stream'][k]]),encoding='utf8')
            oracle=stage/'private/oracle.py'
            s=oracle.read_text(encoding='utf8')
            s=s.replace("assert set(diff) == set(changes)",f"assert set(diff) == (set() if label in {variant!r} else set(changes))")
            oracle.write_text(s,encoding='utf8')
            trace=replay(stage,'private/oracle.py')
            require(trace['rc']==0,str(variant)+' '+trace['stderr'])
    require(replay(root/'packs/delta','private/oracle.py')['rc']==0,'delta references failed')


edits={
    'delta':{
        'D1':[['if old and old.pair == pair:', 'if old and old.parent is node and old.pair == pair:']],
        'D2':[['row.tokens = tokens','row = _Entry(tokens)']]
    },
    'stream':{
        'M1':[['waiting[lo] = hi','waiting[lo] = max(waiting.get(lo, hi), hi)']],
        'M2':[['boundaries = set()','boundaries = []'],['boundaries.update(_marks','boundaries.extend(_marks']]
    }
}

def summary(root,result):
    # The second run diagnostic concerns the semantic content. Preserve original pilot evidence.
    def canonical(text):
        rows=[]
        for line in text.splitlines():
            if "差异" in line and "{" in line:
                prefix, data = line.split("{",1)
                line=prefix+json.dumps(ast.literal_eval("{"+data),sort_keys=True,ensure_ascii=False)
            rows.append(line.strip())
        return rows
    item={}
    for k,v in result.items():
        path=read(root/'run/bindings.json')['bindings'][k]
        prior=read(root/'run/judges'/path/'trace.json')
        def sig(trace):
            return _digest([trace['rc'],canonical(trace['stdout']),trace['stderr'].splitlines()[-1:]])
        probes=v["probe.py"]
        original=sig(probes["orig"])
        item[k]=dict(family=v["family"],repair_hash=v["repair_hash"],stable=sig(prior)==original,
                     sensitive=[key[5:] for key,x in probes.items() if key.startswith("only_") and sig(x)!=original],
                     variants={key:{"rc":x["rc"],"digest":sig(x),"error":x['stderr'].splitlines()[-1:]} for key,x in probes.items()})
    return item

if __name__=='__main__':
    require(sys.argv[1:]==['--trusted-local-code'],'read all files before execution')
    root=home.parent/'BenchRSI-r02'
    check_repairs(root)
    result=run(root,edits)
    target=root/'run/sensitivity_summary.json'
    reviewed=summary(root,result)
    if target.exists():require(reviewed==read(target),'changed results; keep prior run')
    else:_write(target,reviewed)
    for k,v in reviewed.items():
        print(k,v['stable'],v['sensitive'],v['variants']['all']['rc'])
