"""Parallel drafting for fixed, independent tasks, mapped to the sequential finite board by content."""
from campaign import *
from dispatch import init,check
def preissue(n):
    k=path(n).name
    d=Path("dispatch")/k
    assert sealed(Path("locks"),k)['inputs']==tree(Path("inputs")/k)
    init(d,Path("inputs")/k,Path("packs")/k)
def receive(n):
    r=path(n);d=Path('dispatch')/r.name
    left=check(d);right=check(r)
    assert left['public']==right['public'] and left['reviewer']==right['reviewer']
    assert left['guided']==right['guided'] and left['instructions']==right['instructions']
    log={}
    for key,record in left['tickets'].items():
        target,=sorted(k for k,v in right['tickets'].items() if record==v)
        src=d/'tickets'/key/'proposal.json';dest=r/'tickets'/target/'proposal.json'
        gate.proposal(src,left['config'])
        assert not dest.exists() or sha(src)==sha(dest)
        shutil.copyfile(src,dest)
        log[key]=dict(target=target,hash=sha(src))
    seal(Path('locks'),r.name+'-delivery',dict(links=log,tree=tree(d),time=time.time()))
    blind(n)
if __name__=='__main__':globals()[sys.argv[1]](int(sys.argv[2]))
