"""Re-label proposals for an independent, criterion-specific audit."""
from pathlib import Path
import shutil,random
from json import dumps
root=Path(__file__).resolve().parent
work=root/'independent'
work.mkdir()
files=sorted((root/'study/rounds').glob('r*/review/[AB].json'))
assert len(files)==10
random.Random(9353).shuffle(files)
indices={}
for i,p in enumerate(files,1):
    pair=work/f'X{i:02d}'
    pair.mkdir()
    shutil.copyfile(p,pair/'proposal.json')
    shutil.copyfile(p.parent/'task.md',pair/'task.md')
    indices[pair.name]=p.relative_to(root).as_posix()
(root/'independent-map.json').write_text(dumps(indices,indent=2),encoding='utf8')
