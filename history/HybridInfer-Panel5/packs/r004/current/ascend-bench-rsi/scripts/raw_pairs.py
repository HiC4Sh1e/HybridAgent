"""Canonical runner log. Submissions do not supply aggregate metrics.
Run only on authorized results. The runner remains responsible for validating source traces.
"""
from dispatch import read,exact,sha,words,positive,need,_digest,_write
from gate import approved
from pathlib import Path
import sys
def reconstruct(r):
    f,b,v,auth=approved(r)
    cfg=f['config']
    root=r/'evidence'
    receipt=read(root/'receipt.json')
    raw=read(root/'runner.json')
    exact(raw,'receipt_sha256 outcomes samples sources')
    need(raw['receipt_sha256']==sha(root/'receipt.json'),'foreign receipt')
    safe={}
    for file in root.glob('source-*'):
        if file.is_file() and not file.is_symlink():
            need(file.stat().st_size>0,'empty source artifact')
            safe[file.name]=sha(file)
    need(safe and raw['sources']==safe,'no matching source-* logs')
    permitted={s for s,j in auth['contracts'].items() if j['permit']!='none'}
    need(set(raw['outcomes'])==permitted,'missing or unauthorized status')
    compare=len(permitted)==2 and all(x.get('status')=='ok' for x in raw['outcomes'].values())
    need(type(raw['samples'])==list and (bool(raw['samples'])==compare),'missing measurements or improper pairing')
    groups={}
    seen=set()
    required={'A','B'} if cfg['scope']=='history' else {'A','B','AA1','AA2'}
    for row in raw['samples']:
        exact(row,'id pair label workload value')
        need(all(words(row[k]) for k in ('id','pair','label','workload')) and positive(row['value']),'bad observation')
        need(row['id'] not in seen,'duplicate event')
        seen.add(row['id'])
        d=groups.setdefault(row['pair'],{})
        side=row['label']
        need(side in required and side not in d,'duplicate or invalid side')
        d[side]=row
    pairs=[]
    for k,d in groups.items():
        need(set(d)==required and len({x['workload'] for x in d.values()})==1,'unpaired observations')
        pairs.append(dict(id=k,workload=d['A']['workload'],A=d['A']['value'],B=d['B']['value'],
                     aa=None if cfg['scope']=='history' else [d[s]['value'] for s in ('AA1','AA2')]))
    need(receipt['contract_hash']==_digest(cfg),'contract drift')
    return dict(contract_hash=receipt['contract_hash'],artifact='runner.json',outcomes=raw['outcomes'],
                rows=pairs,scope=cfg['scope'])
def export(r):
    path=r/'evidence/measurement.json'
    need(not path.exists(),'never overwrite adapter output')
    _write(path,reconstruct(r))
if __name__=='__main__':export(Path(sys.argv[1]))
