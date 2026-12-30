"""Run maintenance tests in a separate interpreter from the pilot controller."""
from pathlib import Path
import subprocess,sys,unittest
HOME=Path(__file__).resolve().parents[1]

class Maintenance(unittest.TestCase):
    def test_skill_workflow(self):
        p=subprocess.run([sys.executable,'-B','-X','utf8',str(HOME/'maintenance_checks.py')],
                         cwd=HOME,capture_output=True,text=True,encoding='utf8')
        self.assertEqual(p.returncode,0,p.stdout+p.stderr)
        self.assertIn("maintenance OK",p.stdout)
