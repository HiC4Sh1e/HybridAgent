"""Controller upgrade/integrity checks, with no effect on trial scores."""
import sys, tempfile, shutil, copy
from pathlib import Path
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base/'ascend-bench-rsi/scripts'))
from lab import _write,preregister,check,read,require,tree
from cycle import cycle,prepare,fingerprint,lineage
from sensitivity import repaired, test_one

def refused(fn,*args):
    try:fn(*args)
    except ValueError:return
    raise AssertionError(f"unexpected success {fn.__name__}")

def main():
    roots=[base,base.parent/'BenchRSI-r02']
    report=cycle(roots)
    assert report['failed_streak']==2 and report['confirmations']==0 and len(report['retired'])==5
    refused(cycle,roots[::-1])
    refused(cycle,roots[1:])
    refused(cycle,[roots[0],roots[0]])
    with tempfile.TemporaryDirectory() as td:
        work=Path(td)
        prepare(roots,work/'next')
        assert read(work/'next/carry.json')==report
        for d in ('versions','packs'):shutil.copytree(base/d,work/d)
        for n in ('JUDGE.md','instructions.md'):shutil.copyfile(base/n,work/n)
        plan=read(base/'plan.json')
        plan['execution_id']='controller upgrade test'
        _write(work/'plan.json',plan)
        _write(work/'carry.json',{'history':[],'retired':[]})
        f=preregister(work)
        assert f==check(work)
        for name in ('carry.json','JUDGE.md','run/tools/lab.py'):
            dest=work/name
            orig=dest.read_bytes()
            dest.write_bytes(orig+b' ')
            refused(check,work)
            dest.write_bytes(orig)
        assert check(work)==f
        first=work/'run/tickets'/f['order'][0]
        bad=first/'leak.txt'
        bad.write_text('unexpected input',encoding='utf8')
        refused(check,work)
        bad.unlink()
        tag=fingerprint(work,f,{'scorer':'fixture'})
        for key,value in [('target','change'),('execution_id','other'),('hypothesis','change'),('repeats',42)]:
            edited=copy.deepcopy(f)
            edited['plan'][key]=value
            assert tag!=fingerprint(work,edited,{'scorer':'fixture'})
        refused(lineage,work,f,[{'seal':'earlier'}],set())
        (work/'regression.py').write_text("import engine,sys\nsys.exit(0 if engine.value==1 else 1)",encoding='utf8')
        public=work/'public'
        public.mkdir()
        code='value=0'
        new=repaired(code,[['0','1']])
        refused(repaired,code,[['value=3','value=1']])
        assert [test_one(public,work,c,'regression.py')['rc'] for c in (code,new)]==[1,0]
    print("maintenance OK")
if __name__=='__main__':main()
