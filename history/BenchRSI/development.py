"""Development only. Replay the old audit and classify gaps. Never counts toward promotion."""
from pathlib import Path
from collections import Counter
import sys, subprocess, json, os, hashlib
from lab import read, require, digest, _write, tree

def regression(root,assessment,engine):
    record=read(assessment/'record.json')
    sha=subprocess.check_output(['git','-C',str(engine),'rev-parse','HEAD'],text=True).strip()
    require(record['scope']['revision']==sha,'wrong engine version')
    require(not subprocess.check_output(['git','-C',str(engine),'status','--porcelain']).strip(),'dirty engine')
    cards=[read(root/'versions'/v/'references/questions.json') for v in ('base','joint')]
    ids=lambda b:[(x['id'],x['priority'],x['required']) for x in b]
    require(ids(cards[0])==ids(cards[1]),'removed, changed priority or required card')
    delta=[x['id'] for x,y in zip(*cards) if x!=y]
    require(set(delta)==set(sum(read(root/'plan.json')['topics'].values(),[])),'unregistered question change')
    result=dict(engine=sha,trained_on=digest(assessment/'record.json'),development_only=True,
                prior_status=dict(Counter(r["status"] for r in record['results'])),changed=delta,regressions={})
    out=root/'development'
    out.mkdir(exist_ok=True)
    for k in ('as','b','pg','host','order'):
        p=assessment/'evidence'/f'probe_{k}.py'
        env={**os.environ,"PYTHONUTF8":"1","OMP_NUM_THREADS":"2"}
        r=subprocess.run([sys.executable,'-B','-X','utf8',str(p),str(engine)],capture_output=True,encoding='utf8',timeout=180,env=env)
        require(r.returncode==0,'probe '+k+' failed: '+r.stderr[-250:])
        text=r.stdout.replace(str(engine),"<HybridInfer>").strip()
        (out/(k+'.txt')).write_text(text+'\n',encoding='utf-8',newline='\n')
        ref={'host':'probe-host.json','order':'order.txt'}.get(k,k.upper()+'.txt')
        old=(assessment/'evidence'/ref).read_text(encoding='utf-8-sig').strip().replace(str(engine),'<HybridInfer>')
        same=(json.loads(old)==json.loads(text)) if k=='host' else old==text
        result['regressions'][k]=dict(source=digest(p),same=same,log=digest(out/(k+'.txt')))
    result['ready']=all(x['same'] for x in result['regressions'].values())
    _write(out/'history.json',result)
    print({k:v['same'] for k,v in result['regressions'].items()})
    return result['ready']
if __name__=='__main__':
    sys.exit(0 if regression(Path.cwd(),Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve()) else 1)
