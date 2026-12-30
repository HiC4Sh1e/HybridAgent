"""Build a blinded judging folder only after explicit review of all local CPU code."""
from pathlib import Path
import sys, subprocess, os, json, tempfile, shutil, random
from lab import read, tree, check, _write, digest, require, validate_answer, _digest

def replay(directory,entry):
    # Isolation from the answer and guidance, not a security sandbox.
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        shutil.copytree(directory,d,dirs_exist_ok=True)
        env={**os.environ,'PYTHONPATH':'','PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1'}
        p=subprocess.run([sys.executable,"-B","-X","utf8",entry],cwd=d,capture_output=True,encoding='utf-8',
                         errors="replace",env=env,timeout=60)
        return {"rc":p.returncode,"stdout":p.stdout,"stderr":p.stderr}

def collect(root):
    freeze=check(root)
    run=root/'run'
    require(not (run/'judges').exists(),'judge set already opened')
    for k in freeze['order']: validate_answer(run/'tickets'/k,freeze['plan']['budget']['claims'])
    rng=random.Random(freeze['plan']['seed']+17)
    mapping={}
    with tempfile.TemporaryDirectory(dir=run) as td:
        temp=Path(td)
        for name in freeze['plan']['topics']:
            family=temp/'judges'/name
            shutil.copytree(root/'packs'/name,family)
            # Oracle may import ../public. Run on copies.
            oracle=replay(family,'private/oracle.py')
            require(oracle["rc"]==0,f'oracle failed {name}: {oracle["stderr"][-300:]}')
            _write(family/'reference.json',oracle)
            keys=[k for k,v in freeze['tickets'].items() if v['family']==name]
            rng.shuffle(keys)
            for i,key in enumerate(keys):
                ticket=run/'tickets'/key
                target=family/f"case{i+1}"
                target.mkdir()
                mapping[key]=str(target.relative_to(temp/'judges').as_posix())
                if (ticket/'probe.py').exists():
                    shutil.copyfile(ticket/'probe.py',target/'probe.py')
                    with tempfile.TemporaryDirectory() as stage:
                        shutil.copytree(family/'public',stage,dirs_exist_ok=True)
                        shutil.copy(target/'probe.py',stage)
                        trace=replay(stage,'probe.py')
                else:trace=dict(rc=None,stderr='no probe supplied',stdout='')
                _write(target/'trace.json',trace)
                shutil.copyfile(ticket/'answer.json',target/'answer.json')
        (temp/'judges').rename(run/'judges')
    seal={"bindings":mapping,"tickets":tree(run/'tickets'),"inputs":tree(run/'judges'),"freeze":_digest(freeze)}
    _write(run/'bindings.json',seal)
    (run/'evidence.sha256').write_text(_digest(seal),encoding='ascii')
    print("Sheets",len(mapping),"Blind inputs sealed.")
def verify(run,f):
    s=read(run/'bindings.json')
    require((run/'evidence.sha256').read_text(encoding='ascii')==_digest(s) and s['freeze']==_digest(f),"bad seal")
    require(tree(run/'judges')==s['inputs'] and tree(run/'tickets')==s['tickets'],'changed evidence')
    require(set(s['bindings'])==set(f['order']) and len(set(s['bindings'].values()))==len(f['order']),'incomplete mapping')
    return s['bindings']

if __name__=='__main__':
    if sys.argv[1:]!=['--trusted-local-code']:sys.exit('Read engine, probes and oracles before execution. Run with --trusted-local-code only on reviewed local CPU probes.')
    collect(Path.cwd())
