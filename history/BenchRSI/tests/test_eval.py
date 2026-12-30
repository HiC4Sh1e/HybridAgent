import sys, unittest
from pathlib import Path
from copy import deepcopy
from tempfile import TemporaryDirectory
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lab import read,require, _write,validate_answer,_digest
from evaluate import paired,judge_sheet,decide
from cycle import dataset,reasons
ROOT=Path(__file__).resolve().parents[1]
TRUTH={'D':{'kind':'defect','severity':'P0'},'C':{'kind':'clean','severity':'P1'}}
def sheet(state='verified',negative='cleared'):
    return dict(extra={},labels={'D':dict(state=state,claim='' if state=='miss' else '1',why='evidence'),
                                'C':dict(state=negative,claim='',why='evidence')})
def row(arm='base',name='A',r=1,state='verified',negative='cleared',trace=True):
    return judge_sheet("x",dict(arm=arm,rep=r,family=name,guide_chars=100),
        {'claims':[] if state=='miss' else [{'id':'1'}]},TRUTH,
        dict(rc=0 if trace else 1,stdout="probe output"),sheet(state,negative))
def design(n=8,reps=2):
    p=read(ROOT/'plan.json')
    p.update(repeats=reps,topics={str(i):[] for i in range(n)})
    rows=[row(arm,name,r,"verified" if arm=='joint' else 'miss')
        for name in p['topics'] for r in range(1,reps+1) for arm in p['arms']]
    return p,rows,{name:TRUTH for name in p['topics']},[]
class Scoring(unittest.TestCase):
    def test_signal(self):
        d=decide(*design())
        self.assertEqual(d['screen'],'eligible_for_replication')
        self.assertFalse(d['adoption'])
    def test_repeat_is_not_new_cluster(self):
        d=decide(*design(3,8))
        self.assertEqual(d['paired']['p_sign'],.25)
        self.assertEqual(d['screen'],'hold')
    def test_singleton_no_repeat(self):
        self.assertEqual(decide(*design(12,1))['screen'],'hold')
    def test_no_fake_success(self):
        self.assertRaises(ValueError,row,trace=False)
    def test_partial(self):
        a=row(state='seen',negative='silent')
        self.assertEqual((a['recall'],a['coverage'],a['detected']),(0,0,1))
    def test_claim_twice(self):
        g=sheet()
        g['labels']['C'].update(state='alarm',claim='1')
        with self.assertRaises(ValueError):
            judge_sheet('X',{},dict(claims=[{'id':'1'}]),TRUTH,dict(rc=0,stdout='x'),g)
    def test_unknown_not_false(self):
        g=sheet()
        g['extra']['2']={'state':'unknown','why':'unspecified'}
        r=judge_sheet('X',{},dict(claims=[{'id':'1'},{'id':'2'}]),TRUTH,dict(rc=0,stdout='x'),g)
        self.assertEqual((r['unknown'],r['fp']),(1,0))
    def test_absent_judgement(self):
        g=sheet()
        with self.assertRaises(ValueError):
            judge_sheet('X',{},dict(claims=[{'id':'1'},{'id':'2'}]),TRUTH,dict(rc=0,stdout='x'),g)
    def test_new_critical_miss(self):
        p,rows,truth,e=design(30,2)
        for i,x in enumerate(rows):
            if x["family"]=="0" and x["arm"] in ("joint","base"):
                rows[i]=row(x["arm"],"0",x["rep"],'verified' if x["arm"]=="base" else "seen")
        d=decide(p,rows,truth,e)
        self.assertGreater(d['gain'],0.9)
        self.assertEqual(len(d['regressions']),2)
        self.assertEqual(d['screen'],'hold')
    def test_pair_integrity(self):
        p,rows,t,e=design()
        self.assertRaises(ValueError,decide,p,rows[1:],t,e)
        self.assertRaises(ValueError,decide,p,rows+rows[:1],t,e)
    def test_alarm_gate(self):
        p,rows,t,e=design()
        next(x for x in rows if x['arm']=='joint')['fp']=1
        self.assertEqual(decide(p,rows,t,e)['screen'],'hold')
    def test_dispute(self):
        p,rows,t,e=design()
        self.assertEqual(decide(p,rows,t,['conflict'])['screen'],'hold')
    def test_negative_coverage(self):
        p,rows,t,e=design()
        for x in rows:x['coverage']=0
        self.assertEqual(decide(p,rows,t,e)['screen'],'hold')
    def test_no_reused_code(self):
        with TemporaryDirectory() as td:
            root=Path(td)
            for i in ('first','second'):
                d=root/'packs'/i/'public';d.mkdir(parents=True)
                (d/'engine.py').write_text('x = 1 # '+i)
            self.assertRaises(ValueError,dataset,root)
    def test_ties(self):
        self.assertEqual(paired([0,0,0])['p_sign'],1)
    def test_bad_ticket(self):
        with TemporaryDirectory() as td:
            d=Path(td)
            _write(d/'answer.json',dict(claims=[{'id':1}],checks=[]))
            self.assertRaises(ValueError,validate_answer,d,4)

if __name__=="__main__":unittest.main()
