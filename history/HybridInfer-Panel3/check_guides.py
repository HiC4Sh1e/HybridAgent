"""Exercise both renderings on all possible trigger sets and reject accidental overwrite."""
from build_guide import build
from pathlib import Path
from tempfile import TemporaryDirectory
from itertools import combinations
from contextlib import redirect_stdout
import hashlib, io, json
home=Path(__file__).resolve().parent
def files(d):
    return {p.relative_to(d):hashlib.sha256(p.read_bytes()).digest() for p in d.rglob('*') if p.is_file()}
def validate():
    n=0
    for v in [False,True]:
        rules=json.loads(((home/'next' if v else home)/'trigger.json').read_text(encoding='utf8'))
        for old in [True,False]:
            baseline=home/('old' if old else 'skills')/'ascend-serving-eval'
            before=files(baseline)
            for i in range(6):
                for selected in combinations(rules,i):
                    with TemporaryDirectory() as d:
                        target=Path(d)/'guide'
                        build(target,selected*2,old=old,refined=v)
                        content=(target/'SKILL.md').read_text(encoding='utf8')
                        assert all(content.count(rule['ask'])==int(key in selected) for key,rule in rules.items())
                        after=files(target)
                        expected={Path('SKILL.md')} if selected else set()
                        assert before.keys()==after.keys() and {p for p in before if before[p]!=after[p]}==expected
                        try:build(target,selected)
                        except FileExistsError:pass
                        else:raise AssertionError('existing folder replaced')
                        n+=1
            assert files(baseline)==before
    with TemporaryDirectory() as d:
        try:build(Path(d)/'guide',['unsupported'])
        except ValueError:pass
        else:raise AssertionError('unknown trigger accepted')
    return n
if __name__=='__main__':
    with redirect_stdout(io.StringIO()):count=validate()
    print(count,"trigger combinations passed")
