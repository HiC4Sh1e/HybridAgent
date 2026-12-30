"""Issue one retrospective anonymous shadow packet for reviewer calibration only."""
import sys
from pathlib import Path
import shutil
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'skills/ascend-bench-rsi/scripts'))
from dispatch import tree,sha,need,_write
from gate import binding
r=Path(sys.argv[1]);binding(r)
p=ROOT/'shadow'/r.name
shutil.copytree(r/'public',p)
for side in 'AB':
    shutil.copyfile(r/'review'/(side+'.json'),p/(side+'.json'))
shutil.copytree(ROOT/'study/rounds/r001/reviewer',p/'rubric')
_write(p.with_suffix('.json'),tree(p))
print('Anonymous calibration, no implementation authority.')
