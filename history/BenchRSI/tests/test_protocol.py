import unittest,sys,shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lab import _write,read,check,preregister
from review import verify
from cycle import dataset, cycle
from evaluate import evaluate

BASE=Path(__file__).resolve().parents[1]
class Protocol(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)
        for d in ("versions","packs"):
            shutil.copytree(BASE/d,self.path/d)
        for f in ('plan.json','instructions.md'):
            shutil.copy(BASE/f,self.path/f)
    def test_inputs_are_separate(self):
        f=preregister(self.path)
        self.assertEqual(len(f['order']),15)
        for k,t in f['tickets'].items():
            self.assertEqual(('guide.md' in t['inputs']),t['arm']!='free')
            self.assertFalse({'oracle.py','truth.json','answer.json'} & set(t['inputs']))
            self.assertEqual((self.path/'run/tickets'/k/'engine.py').read_bytes(),
                              (self.path/'packs'/t['family']/'public/engine.py').read_bytes())
    def test_old_pack_blocked(self):
        _write(self.path/'carry.json',dict(retired=list(dataset(self.path))))
        self.assertRaises(ValueError,preregister,self.path)
    def test_freeze_twice(self):
        preregister(self.path)
        self.assertRaises(ValueError,preregister,self.path)
    def test_altered_case(self):
        f=preregister(self.path)
        path=self.path/'run/tickets'/f['order'][0]/'contract.md'
        path.write_text('altered')
        self.assertRaises(ValueError,check,self.path)
    def test_truth_changed(self):
        preregister(self.path)
        p=next((self.path/'packs').glob('*/private/truth.json'))
        p.write_text('[]')
        self.assertRaises(ValueError,check,self.path)
    def test_invalid_prompts(self):
        p=self.path/'plan.json'
        plan=read(p)
        plan['topics']['oak']=['R01','R01']
        _write(p,plan)
        self.assertRaises(ValueError,preregister,self.path)
    def test_cross_round_seal(self):
        self.assertRaises(ValueError,cycle,[BASE,BASE])
    def test_reproduce_pilot(self):
        published=read(BASE/'run/decision.json')
        self.assertEqual(published,evaluate(BASE))
        self.assertEqual(len(published['rows']),15)
    def test_stale_artifact(self):
        shutil.copytree(BASE/'run',self.path/'run')
        target=next((self.path/'run/judges').glob('*/case1/answer.json'))
        target.write_text('{}')
        self.assertRaises(ValueError,evaluate,self.path)

if __name__=='__main__':unittest.main()
