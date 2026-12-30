"""Post-hoc check of the original reader on the R4 padding-bit counterexample."""
from pathlib import Path
import json,sys,hashlib
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'source'))
import torch
from hybridinfer.core import snapshot as snap
torch.set_num_threads(1)
t=torch.randn((2,2,2,32,16),generator=torch.Generator().manual_seed(295))
text=snap.pack_page(t)
alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
j=len(text)-(3 if text.endswith("==") else 2)
changed=text[:j]+alphabet[alphabet.index(text[j])^1]+text[j+1:]
assert text!=changed and snap.pack_page(snap.unpack_page(changed,t))==text
meta=json.loads((root/'study/rounds/r004/evidence/source-timings.json').read_text(encoding='utf8'))
assert all(meta['outcomes'][k]['reason'].endswith('representation: rejected') for k in 'AB')
evidence=dict(test='noncanonical trailing padding bit, FP32, window 32',original='accepted, exact decoded contents',
             sample=hashlib.sha256(changed.encode('ascii')).hexdigest(),candidates=meta['outcomes'])
print(evidence['original'])
(root/'report/compatibility.json').write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf8',newline='\n')
