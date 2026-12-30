"""One HybridRSI Mode A decision per matched proposal round."""
from dispatch import *
from hybridrsi.control import Board
def host(r,seconds):
    f=check(r)
    board_path=r/'board'
    need(not board_path.exists(),'board exists')
    os.environ['RSI_MAX_WAIT']=str(seconds)
    deadline=time.time()+seconds
    b=Board(board_path,deadline,'proposal-review')
    try:
        cmd=b.wait('incumbent',['panel'],plan_digest=sha(r/'freeze.json'),scenarios=[f['config']['family']],target=f['config']['metric'])
        if cmd['op']!='try':
            b.finish('stopped' if cmd['op']=='stop' else 'expired',adopted=False)
            return
        last=None
        while time.time()<deadline:
            if b.stopping():
                b.finish('stopped',adopted=False)
                return
            state=('calibration' if (r/'authorization.sha256').is_file() else
                   'anonymous-review' if (r/'binding.sha256').is_file() else 'design')
            n=len(list((r/'tickets').glob('*/proposal.json')))
            if last!=(state,n) or time.time()-b.state['progress_at']>60:
                b.update(state,collected=n,total=2)
                last=state,n
            if (r/'result.sha256').is_file():
                from measure import verify
                z=verify(r)
                from guidance import assess
                status={k:x['status'] for k,x in read(r/'evidence/measurement.json')['outcomes'].items()}
                g=assess(z['preferred'],z['measured'],status)
                b.decision(g['acceptable'],'incumbent',dict(guidance=g,preferred=z['preferred'],measured=z['measured'],
                       outcome=z['outcome'],advice=z['advice'],result=sha(r/'result.json')))
                b.finish('finished',adopted=False)
                return
            time.sleep(1)
        b.finish('expired',adopted=False)
    except Exception as exc:
        b.finish('failed',adopted=False,error=str(exc))
        raise
if __name__=='__main__':host(Path(sys.argv[1]),int(sys.argv[2]))
