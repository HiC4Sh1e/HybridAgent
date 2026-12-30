"""Optional diagnostic. Run only on trusted Python fixtures after grading.
Each private/repairs.json maps defect ids to lists of [unique_text, replacement] pairs.
Score changes never flow back to an already graded run.
"""
from pathlib import Path
import sys, shutil, tempfile
from lab import read, check, require, _write, _digest
from review import replay, verify

def repaired(source, edits):
    for before, after in edits:
        require(before and before != after and source.count(before)==1,"ambiguous or empty replacement")
        source=source.replace(before,after)
    compile(source,"engine.py","exec")
    return source

def fingerprint(trace):
    return _digest([trace["rc"],trace["stdout"].strip(),trace["stderr"].strip().splitlines()[-1:]])

def test_one(public, ticket, src, name):
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        shutil.copytree(public,d,dirs_exist_ok=True)
        (d/'engine.py').write_text(src,encoding='utf8',newline='\n')
        shutil.copyfile(ticket/name,d/name)
        return replay(d,name)

def run(root,extra=None):
    work=root/'run'
    f=check(root)
    mapping=verify(work,f)
    require((work/'decision.json').exists(),'complete grading first')
    out={}
    for family in f['plan']['topics']:
        p=root/'packs'/family
        truth=read(p/'private/truth.json')
        ids=[t['id'] for t in truth if t['kind']=='defect']
        edits=extra[family] if extra is not None else read(p/'private/repairs.json')
        require(set(ids)==set(edits) and all(edits.values()),'incomplete repair manifest')
        source=(p/'public/engine.py').read_text(encoding='utf-8-sig')
        versions={'orig':source,'all':repaired(source,[pair for k in ids for pair in edits[k]])}
        versions.update({'only_'+key:repaired(source,edits[key]) for key in ids})
        for key,case in mapping.items():
            if case.split('/')[0]!=family:continue
            ticket=work/'tickets'/key
            prior=read(work/'judges'/case/'trace.json')
            entry=out[key]=dict(family=family,repair_hash=_digest(edits),posthoc=extra is not None)
            for name in ('probe.py','regression.py'):
                if not (ticket/name).is_file():continue
                entry[name]={}
                for k,v in versions.items():
                    trace=test_one(p/'public',ticket,v,name)
                    entry[name][k]=dict(rc=trace["rc"],signature=fingerprint(trace),stdout=trace["stdout"],stderr=trace["stderr"])
            probes=entry.get('probe.py',{})
            if probes:
                entry['stable']=fingerprint(prior)==probes['orig']['signature']
                entry['sensitive']=[k for k in ids if probes['only_'+k]['signature']!=probes['orig']['signature']]
            reg=entry.get('regression.py')
            if reg:
                entry['expected_direction']=reg['orig']['rc']==1 and reg['all']['rc']==0
    return out

if __name__=='__main__':
    require(sys.argv[1:]==['--trusted-local-code'],'review all code before executing')
    root=Path.cwd()
    target=root/'run/diagnostic.json'
    require(not target.exists(),'diagnostic already recorded')
    stats=run(root)
    _write(target,stats)
    print('answers',len(stats),'stable',sum(x.get('stable',False) for x in stats.values()),
          'direction candidates for human review',sum(x.get('expected_direction',False) for x in stats.values()))
