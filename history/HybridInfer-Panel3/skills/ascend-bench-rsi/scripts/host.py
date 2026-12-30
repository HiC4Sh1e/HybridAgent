"""Live experiment worker. HybridRSI Mode A handles the decision inbox and heartbeat."""
from pathlib import Path
import sys,time,os,traceback
from hybridrsi.control import Board
from hybridrsi.experiment import _write,_digest
from lab import check,read

def run(root,seconds):
    f=check(root)
    work=root/'run'
    clock=work/'board'
    if (clock/'shared_board.json').exists():raise RuntimeError('do not overwrite an existing board')
    deadline=time.time()+seconds
    os.environ.setdefault('RSI_MAX_WAIT',str(seconds))
    board=Board(clock,deadline,'bench-review')
    try:
        while True:
            action=board.wait('base',['joint'],plan_digest=_digest(f),scenarios=list(f['plan']['topics']),target=f["plan"]["hypothesis"])
            if action['op']=='try':break
            if action['op']=='profile':
                board.update('review',summary=f['plan']['scoring'])
                continue
            board.finish({"stop":"stopped","next":"finished"}.get(action["op"],"expired"),adopted=False)
            return
        last=-1
        while time.time()<deadline:
            if board.stopping():
                board.finish('stopped',adopted=False)
                return
            done=sum((work/'tickets'/key/'answer.json').is_file() for key in f['order'])
            if done!=last or time.time()-board.state['progress_at']>60:
                board.update("blind-review",collected=done,total=len(f['order']))
                last=done
            if (work/'decision.json').is_file():
                from evaluate import evaluate
                verdict=evaluate(root)
                if verdict!=read(work/'decision.json'):raise ValueError('decision differs from sealed inputs')
                accepted=verdict['screen'] == 'eligible_for_replication'
                board.decision(accepted,"base",dict(screen=verdict['screen'],reasons=verdict['reasons'],gain=verdict['gain']))
                board.finish('finished',adopted=False,next_action=verdict["next"])
                return
            time.sleep(1)
        board.finish("expired",adopted=False)
    except Exception:
        board.finish("failed",adopted=False,error=traceback.format_exc().splitlines()[-1])
        raise

if __name__=="__main__":
    run(Path(sys.argv[1]).resolve(),int(sys.argv[2]) if len(sys.argv)>2 else 3600)
