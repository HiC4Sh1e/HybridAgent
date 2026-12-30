"""HybridRSI outer loop for benchmark revisions. Uses frozen evidence, never edits a baseline."""
from pathlib import Path
from collections import Counter
import argparse, ast, hashlib, shutil, json
from lab import check, read, tree, require, _write, _digest
from evaluate import evaluate

def signature(path):
    # Detect simple copies including reformatting. Humans must still review semantic near-duplicates.
    code=ast.parse((path/'public/engine.py').read_text(encoding='utf-8-sig'))
    return _digest(ast.dump(code,include_attributes=False))

def dataset(root):
    paths=sorted(p for p in (root/'packs').iterdir() if p.is_dir())
    marks=[signature(p) for p in paths]
    require(len(marks)==len(set(marks)),"duplicate scenario code under a different family")
    return set(marks)

def reasons(items,truth):
    found=Counter()
    for x in items:
        family=x['family']
        for key,state in x['detail'].items():
            if state in ('miss','seen','silent','alarm'):
                found[family,key,state]+=1
    rank={'alarm':0,'miss':1,'seen':2,'silent':3}
    response={'miss':'拆成可证伪的生命周期问题，加入不同顺序的最小反例',
              'seen':'要求运行独立对照，定位第一个实际与预期分叉的观察点',
              'alarm':'写明允许行为与禁止行为，只改一个合同前提做反向验证',
              'silent':'增加正确路径对照，显式排除一条最容易被误报的解释'}
    out=[]
    for (family,key,state),count in sorted(found.items(),key=lambda t:(rank[t[0][2]],truth[t[0][0]][t[0][1]]['severity'],-t[1],t[0])):
        out.append(dict(family=family,item=key,state=state,count=count,priority=truth[family][key]['severity'],
                        action=response[state]))
    return out

def cycle(roots):
    history=[]
    seen=set()
    streak=0
    confirmations=0
    pair=None
    for root in roots:
        f=check(root)
        r=evaluate(root)
        require(r==read(root/'run/decision.json'),'unsealed results')
        board=read(root/'run/board/shared_board.json')
        require(board["stage"]=="finished" and board["rounds"]==1 and board["adopted"] is False
                and board["plan_digest"]==_digest(f) and board['last']['screen']==r['screen'],'unfinished or wrong board')
        marks=dataset(root)
        require(not seen.intersection(marks),'holdout reuse: prior engine found')
        seen.update(marks)
        tag=_digest(dict(versions=tree(root/'versions'),policy=f['plan']['gates'],scoring=f['plan']['scoring'],
                         budget=f['plan']['budget'],arms=f['plan']['arms'],scorer=r['scorer'],
                         instructions=f['inputs']['instructions.md']))
        if pair!=tag:confirmations=0
        pair=tag
        passed=r['screen']=='eligible_for_replication'
        streak=0 if passed else streak+1
        confirmations=confirmations+1 if passed else 0
        history.append(dict(revision=f['plan']['revision'],seal=r["freeze"],pair=pair,
                            screen=r["screen"],reasons=r["reasons"],gain=r["gain"]))
    truth={n:{x["id"]:x for x in read(root/'packs'/n/'private/truth.json')} for n in f['plan']['topics']}
    queue=reasons([v for v in r['rows'] if v['arm']=='joint'],truth)
    goal=max(f['plan']['gates']['min_confirmations'],2)
    state=("stop_and_redesign" if streak>=5 else "change_hypothesis" if streak>=3 else
           "request_human_review" if confirmations>=goal else
           "replicate_fresh" if confirmations else "keep_incumbent")
    actions=list(r["next"])
    if not queue:actions.insert(0,"换用多组件耦合和无缺陷混合样本，验证是否存在难度上限")
    if state=="request_human_review":actions=["交叉检查场景来源，补真实工程迁移实验，并向负责人申请评审。未授权前不合入。"]
    return dict(history=history,next_state=state,auto_merge=False,failed_streak=streak,confirmations=confirmations,
                actions=actions,queue=queue,retired=sorted(seen),new_inputs_required=True)

def prepare(roots,dest):
    require(not dest.exists(),"new directory required")
    report=cycle(roots)
    require(report['next_state'] not in ('stop_and_redesign','request_human_review'),'review required before another trial')
    root=roots[-1]
    dest.mkdir(parents=True)
    (dest/'packs').mkdir()
    shutil.copytree(root/'versions',dest/'versions')
    for name in ('instructions.md','JUDGE.md'):
        shutil.copyfile(root/name,dest/name)
    p=read(root/'plan.json')
    p.update(revision="NEXT",topics={},hypothesis="",repeats=p['gates']['min_repeats'])
    _write(dest/'plan.json',p)
    _write(dest/'carry.json',report)
    (dest/'NEXT.md').write_text("# 下一轮\n\n先阅读 carry.json。不得把上一轮样本作为本轮留出。更新 plan.json 的 revision、hypothesis、topics 和新增案例。版本变化必须重新累计确认。复验轮冻结版本与评分合同。用同一组管理脚本在本目录运行。\n",encoding='utf8')
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('rounds',type=Path,nargs='+')
    cli.add_argument('--prepare',type=Path)
    a=cli.parse_args()
    if a.prepare:prepare(a.rounds,a.prepare)
    else:print(json.dumps(cycle(a.rounds),ensure_ascii=False,indent=2))
