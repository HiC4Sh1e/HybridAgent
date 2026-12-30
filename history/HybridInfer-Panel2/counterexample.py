"""Validate independent raters' objection to a cost estimate. No code change or timing."""
from prepare import *
from dispatch import _write
from measure import verify
import runpy
sys.path.insert(0,str(root/'source'))
from hybridinfer.core.cache import Cursor,WindowPages
from hybridinfer import EngineConfig
import torch
r=Path('study/rounds/r001')
verify(r)
C=runpy.run_path(str(r/'implementation/A/candidate.py'))['Store']
pages=WindowPages(EngineConfig(),'cpu',torch.float32)
s=C(128,pages)
short=b'a'*4096
long=short+b'b'*(65536-len(short)-16)+b'c'*16
q=short+b'd'*(65536-len(short)-16)+b'c'*16
a=Cursor(pages.acquire(),1024,None)
b=Cursor(pages.acquire(),16384,None)
s.remember(0,short,a)
s.remember(0,long,b)
calls=0
def watch(frame,event,fn):
    global calls
    if event=='c_call' and getattr(fn,'__name__',None)=='startswith' and fn.__self__ is q:calls+=1
sys.setprofile(watch)
try:
    for i in range(1200):
        assert s.match(0,q) is a
finally:sys.setprofile(None)
print(calls)
_write(Path('records/contacts.json'),dict(lookups=1200,full_checks=calls,unique_per_length=True,short_hit=True))
