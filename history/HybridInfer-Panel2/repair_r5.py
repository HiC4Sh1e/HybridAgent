"""Evidence correction only. Reuse the exact authorization and all approved files.
No re-dispatch, new approval, new panel or change to the formal campaign.
"""
from prepare import *
from dispatch import _write
from measure import verify
import difflib
d=study/'rounds/r005'
x=Path('correction/r005')
assert verify(d)['outcome']=='both_invalid'
assert not x.exists()
x.parent.mkdir(exist_ok=True)
shutil.copytree(d,x,ignore=shutil.ignore_patterns('board','evidence','result.json','result.sha256'))
assert tree(x/'implementation')==tree(d/'implementation')
src=Path('test_prefill.py').read_text(encoding='utf8')
alt=src.replace('        start=time.perf_counter_ns()', '        before=engine.stats()["sampled_tokens"]\n        start=time.perf_counter_ns()').replace('assert engine.stats()["sampled_tokens"]==','assert engine.stats()["sampled_tokens"]-before==')
Path('test_prefill_delta.py').write_text(alt,encoding='utf8',newline='\n')
Path('correction/test.diff').write_text(''.join(difflib.unified_diff(src.splitlines(True),alt.splitlines(True),fromfile='test_prefill.py',tofile='test_prefill_delta.py')),encoding='utf8')
driver=Path('run.py').read_text(encoding='utf8').replace("Path('study/rounds')","Path('correction')").replace("'test_'+cfg['family']","'test_prefill_delta'").replace("'run.py'","'run_delta.py'")
Path('run_delta.py').write_text(driver,encoding='utf8',newline='\n')
seal(x.parent,'before',dict(time=time.time(),files={name:sha(Path(name)) for name in ['test_prefill_delta.py','run_delta.py','test_prefill.py','run.py']},source_result=sha(d/'result.json'),auth=sha(d/'authorization.json'),corrected='counter delta only, 18 pairs, no change to model or policy'))
print('R5 recheck locked before timing')
