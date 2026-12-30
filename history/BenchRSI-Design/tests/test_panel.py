import copy,json,sys,tempfile,unittest,shutil
from pathlib import Path
from unittest.mock import patch
HOME=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HOME/'skills/ascend-bench-rsi/scripts'))
import dispatch,gate,measure,raw_pairs,panel,guidance
from dispatch import read,sha,_write
from hybridrsi.control import Board,submit

def verdict():
    return dict(decision='tie',why='controlled',equivalent=True,bound='floor',
        probabilities=dict(A=.1,B=.2,tie=.7),plans={k:dict(feasible=True,permit='control',range=[10,20],
        reason='same mechanism',falsifier='compare bytes') for k in 'AB'})
def item(key='tie'):
    q=guidance.assess(key,key,dict(A='ok',B='ok'))
    return dict(preferred=key,measured=key,forecast=0,execution='fixed',scope='cpu',advice=[],
        guidance=q,versions=dict(guide='v1',reviewer='r1'))
class Scores(unittest.TestCase):
    def test_tie_sufficient(self):
        z=panel.summarize([item() for i in range(3)])
        self.assertEqual((z['state'],z['preferred_rate'],z['acceptable_rate']),('sufficient_review',0,1))
        self.assertFalse(z['all_preferred'] or z['allow_auto_adoption'])
    def test_change_restart(self):
        rows=[item() for i in range(3)]
        rows[-1]['versions']['reviewer']='r2'
        self.assertEqual(panel.summarize(rows)['acceptable_streak'],1)
        rows[-1]['versions']['guide']='new'
        self.assertRaises(ValueError,panel.summarize,rows)
    def test_budget(self):
        self.assertEqual(panel.summarize([item('plain')]*3)['state'],'redesign')
        self.assertEqual(panel.summarize([item('tie')],1,1,3)['state'],'limit')
        self.assertRaises(ValueError,panel.summarize,[item()]*6)
    def test_failures(self):
        for measured in ['guided','tie','plain','uncertain','unobserved','both_invalid']:
            for statuses in [{},{'A':'ok'},{'A':'incorrect','B':'incorrect'},{'A':'blocked','B':'ok'}]:
                self.assertFalse(guidance.assess('tie',measured,statuses)['acceptable'])
    def test_shared_limit(self):
        d=dict(scope='same model',evidence='compare reference',shared_gap='observed',probe='both_stalled')
        self.assertEqual(guidance.shared_limit(d),'shared_gap_unattributed')
        d.update(budget_matched=True,evidence_sufficient=True,independent_reference=True,fresh_pairs=2)
        self.assertEqual(guidance.shared_limit(d),'possible_model_limit_stop')
    def test_noise_not_equivalence(self):
        d=dict(scope='cpu',direction='min',margin=.03)
        xs=[dict(A=100,B=107,aa=[80,120]) for i in range(12)]
        self.assertEqual(measure.calculate(d,xs)['winner'],'uncertain')
        d.update(scope='history',direction='max')
        self.assertEqual(measure.calculate(d,[dict(A=100,B=107,aa=None)]*12)['winner'],'B')

class Protocol(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        import io,contextlib
        silent=contextlib.redirect_stdout(io.StringIO())
        silent.__enter__()
        self.addCleanup(silent.__exit__,None,None,None)
        self.study=Path(t.name)/'study'
        panel.create(self.study)
        self.args=self.study,HOME/'inputs/metadata',HOME/'skills'
        panel.start(*self.args)
        self.r=self.study/'rounds/r001'
        self.tickets=list((self.r/'tickets').iterdir())
        for path in self.tickets:
            _write(path/'proposal.json',dict(policy={},model='P50/P90/P99',safety='safe',mechanism='method',verify='ok',future='roll back'))
    def approved(self):
        gate.blind(self.r)
        _write(self.r/'review/verdict.json',verdict())
        gate.approve(self.r)
    def raw(self):
        self.approved()
        measure.begin(self.r)
        e=self.r/'evidence'
        log=e/'source-events.json'
        samples=[dict(id=str(i)+k,pair=str(i),workload='seed1',label=k,value=10) for i in range(12) for k in ('AA1','B','A','AA2')]
        _write(log,samples)
        _write(e/'runner.json',dict(samples=samples,receipt_sha256=sha(e/'receipt.json'),sources={log.name:sha(log)},
            outcomes={s:dict(status='ok',reason='test') for s in 'AB'}))
        return e
    def test_no_self_disclosure(self):
        a=self.tickets[0]/'proposal.json'
        _write(a,dict(read(a),model='I am the guided arm.'))
        self.assertRaises(ValueError,gate.blind,self.r)
    def test_compartments(self):
        self.assertEqual(sum((t/'guide').exists() for t in self.tickets),1)
        for f in ('instructions.md','objective.json','task.md','baseline.py'):
            self.assertEqual(*[sha(t/f) for t in self.tickets])
        gate.blind(self.r)
        self.assertEqual(set(i.name for i in (self.r/'review').iterdir()),{'rubric','task.md','objective.json','baseline.py','A.json','B.json'})
        self.assertFalse((self.r/'implementation').exists())
        self.assertRaises(FileNotFoundError,measure.begin,self.r)
    def test_unauthorized(self):
        x=self.tickets[0]/'__pycache__/impl.py'
        x.parent.mkdir()
        x.write_text('unexpected')
        self.assertRaises(ValueError,gate.blind,self.r)
    def test_pending(self):
        self.assertRaises(ValueError,panel.start,*self.args)
        self.assertEqual(panel.status(self.study)['pending'],'r001')
    def test_rejected_cannot_run(self):
        v=verdict()
        v.update(decision='reject',equivalent=False)
        self.assertRaises(ValueError,gate.validate,v,read(self.r/'public/objective.json'))
    def test_changed_verdict(self):
        self.approved()
        _write(self.r/'review/verdict.json',dict(verdict(),why='changed'))
        self.assertRaises(ValueError,measure.begin,self.r)
    def test_source_required(self):
        e=self.raw()
        (e/'source-events.json').unlink()
        self.assertRaises(ValueError,raw_pairs.export,self.r)
    def test_fake_aggregate(self):
        e=self.raw()
        raw_pairs.export(self.r)
        p=e/'measurement.json'
        fake=read(p)
        fake['artifact']='receipt.json'
        fake['rows'][1]['A']=.0001
        _write(p,fake)
        self.assertRaises(ValueError,measure.result,self.r)
    def test_bad_pairs(self):
        e=self.raw()
        f=e/'runner.json'
        for key,value in [('workload','other'),('id','0AA1'),('value',-1)]:
            obj=read(f)
            data=copy.deepcopy(obj)
            data['samples'][1][key]=value
            _write(f,data)
            self.assertRaises(ValueError,raw_pairs.export,self.r)
            _write(f,obj)
    def test_integrated(self):
        import time,threading,panel_host
        from hybridrsi.control import status
        e=self.raw()
        raw_pairs.export(self.r)
        dispatch.seal(self.r,'result',measure.result(self.r))
        self.assertEqual(measure.verify(self.r)['outcome'],'tie')
        t=threading.Thread(target=panel_host.host,args=(self.r,12),daemon=True)
        t.start()
        q=self.r/'board'
        for i in range(150):
            if (q/'shared_board.json').exists() and status(q)['stage']=='waiting':break
            time.sleep(.02)
        submit(q,'try','panel','unittest',expected=status(q)['revision'])
        t.join(10)
        self.assertEqual(status(q)['stage'],'finished')
        self.assertTrue(status(q)['accepted'])
        self.assertEqual(panel.status(self.study)['acceptable'],1)
        self.assertRaises(ValueError,panel.start,*self.args)
if __name__=='__main__':unittest.main()
