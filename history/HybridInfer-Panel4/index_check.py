"""Verify the archive, delivered designs and upstream snapshots without running historical code."""
from campaign import *
from zipfile import ZipFile

def check():
    if not __debug__:raise RuntimeError('enable assertions')
    for folder in ['source','integrated']:
        with ZipFile(folder+'.zip') as z:
            assert z.testzip() is None
            paths=set()
            for p in z.namelist():
                if p.endswith('/'):continue
                assert (Path(folder)/p).read_bytes()==z.read(p),p
                paths.add(p)
            assert set(tree(Path(folder)))==paths
            print(folder,z.comment.decode())
    for n in range(2,6):
        key=f'r{n:03}'
        d=Path('dispatch')/key
        meta=sealed(Path('locks'),key+'-delivery')
        assert tree(d)==meta['tree']
        for old,row in meta['links'].items():
            assert sha(d/'tickets'/old/'proposal.json')==row['hash']==sha(path(n)/'tickets'/row['target']/'proposal.json')
    for n,side in [(4,'A'),(5,'A')]:
        mod='scheduler' if n==5 else 'timing'
        code=(path(n)/'implementation'/side/'candidate.py').read_text(encoding='utf8')
        assert code[code.index('def '):] in (Path('integrated/hybridinfer/core')/(mod+'.py')).read_text(encoding='utf8')
    print('Four pre-issued pairs bound exactly; R4 and R5 functions match originals.')
if __name__=='__main__':check()
