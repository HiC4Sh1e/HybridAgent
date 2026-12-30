"""Additional sensitivity diagnostics for the pilot only. Independent of primary scoring.
Only run after reviewing and trusting the entire local fixture/probe set."""
import json,sys,tempfile
from pathlib import Path
from lab import read,_write,_digest,require,check
from review import replay,verify

def edit(text,a,b):
    assert text.count(a)==1,a
    return text.replace(a,b)
def change(text,token):
    if token=='O1':
        return edit(text,'item = request.source if request.cost == 0 else _Snapshot(target)','item = self._records.get(target) or _Snapshot(target)')
    if token=='O2':
        t=edit(text,'                self._records.move_to_end(record.tokens)\n','')
        return edit(t,'            request.source.readers += 1','            self._records.move_to_end(request.source.tokens)\n            request.source.readers += 1')
    if token=='P1':
        return edit(text,'        rounds.update(','        if card.rank == 0:\n            rounds.update(')
    if token=='P2':
        return edit(text,'gaps.update({chunk.ms - prev: 1, 0: chunk.accepted})','gaps[chunk.ms - prev] += 1\n        gaps[0] += chunk.accepted')
    if token=='E1':
        return edit(text,'tuple(sorted(self.ring))','min(self.ring[i:]+self.ring[:i] for i in range(len(self.ring)))')
    if token=='E2':
        a=text.index('        for batch in zip_longest')
        b=text.index('    def _execute',a)
        return text[:a]+"""        for device,limit in self._limits.items():
            need = sum(max((op.width for op in q if device in op.ring),default=0) for q in wave)
            if need > limit:
                return False
        return True

"""+text[b:]
    raise ValueError(token)

def normal(x):
    return (x['rc'],x['stdout'].strip(),x['stderr'].splitlines()[-1:] if x['rc']!=0 else [])
def assess(root):
    f=check(root)
    mapping=verify(root/'run',f)
    results={}
    for tid,case in mapping.items():
        family=case.split('/')[0]
        targets=[r['id'] for r in read(root/'packs'/family/'private/truth.json') if r['kind']=='defect']
        data=root/'run/judges'/case
        source=(root/'packs'/family/'public/engine.py').read_text(encoding='utf8')
        original=normal(read(data/'trace.json'))
        entry={}
        for edits in [[],[targets[0]],[targets[1]],targets]:
            t=source
            for token in edits:t=change(t,token)
            with tempfile.TemporaryDirectory() as tmp:
                d=Path(tmp)
                (d/'engine.py').write_text(t,encoding='utf8')
                (d/'probe.py').write_bytes((data/'probe.py').read_bytes())
                out=normal(replay(d,'probe.py'))
                entry['+'.join(edits) or 'unchanged']=dict(same=out==original,code=out[0],digest=_digest(out),
                                                          error=out[-1])
        results[tid]=entry
    return results

if __name__=='__main__':
    require(sys.argv[1:]==['--trusted-local-code'],'requires review of all executable files')
    r=assess(Path.cwd())
    _write(Path('run/sensitivity.json'),r)
    print("stable replay",sum(x['unchanged']['same'] for x in r.values()))
    print('single repair changed output or exit',sum(not test['same'] for x in r.values() for k,test in x.items() if len(k)==2))
    print('combined repair changed exit',sum(test['code']!=0 for x in r.values() for k,test in x.items() if '+' in k))
