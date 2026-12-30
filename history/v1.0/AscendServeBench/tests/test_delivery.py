"""Offline checks over the release bank, not just the CLI's synthetic test cards."""
import csv
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT/"ascend-serving-eval/scripts"
sys.path[:0]=[str(ROOT/"tools"),str(SCRIPTS)]
import build
import commit_log
import bench

def json_file(rel):
    return json.loads((ROOT/rel).read_text(encoding="utf-8-sig"))

class Delivery(unittest.TestCase):
    def test_review_status_and_priority(self):
        rows=build.rows()
        self.assertEqual([r["id"] for r in rows], list(bench.load_cards()))
        self.assertEqual(len(rows),70)
        self.assertEqual(Counter(r["priority"] for r in rows),{"P0":31,"P1":34,"P2":5})
        self.assertEqual(Counter(r["level"] for r in rows),{"题面审阅":36,"模拟试答":6,
             "受阻演练":1,"历史试答":2,"历史复算":7,"CPU 局部回归":12,"静态核对":1,"提交记录核对":5})
        self.assertEqual({r["id"] for r in rows if r["required"]},bench.REQUIRED_IDS)

    def test_current_outputs_and_separation(self):
        products=build.products()
        for fn,text in products.items():
            self.assertEqual((ROOT/fn).read_bytes(),text.encode("utf-8"),f"rebuild {fn}")
        md=products["questions-only.md"]
        self.assertEqual(md.count("**问题**"),70)
        self.assertNotIn("引导意图",md)
        self.assertNotIn("https://",md)
        self.assertEqual(products["AscendServeBench.html"].count('class="card"'),70)
        self.assertEqual(products["AscendServeBench.md"].count("**核验方法**"),70)
        with (ROOT/"review.csv").open(encoding="utf-8-sig",newline="") as src:
            self.assertEqual([r["编号"] for r in csv.DictReader(src)],list(bench.load_cards()))

    def test_commit_metadata_only(self):
        onelist=[{"sha":"X","parents":[{"sha":"Y"}],"files":[{"patch":"not included"}],
                   "commit":{"message":"claim","committer":{"date":"time","name":"name"}}}]
        self.assertEqual(commit_log.select(onelist),[dict(sha="X",parents=["Y"],utc="time",message="claim")])
        self.assertEqual(commit_log.commit_url("owner/repo","topic/a&b",8),
                         "https://api.github.com/repos/owner/repo/commits?per_page=8&sha=topic%2Fa%26b")
        for bad in ["..","../x","owner/repo/commits","https://host/path"]:
            with self.assertRaises(ValueError):
                commit_log.commit_url(bad)
        with self.assertRaises(ValueError):
            commit_log.commit_url("o/r",limit=101)

    def test_sources_and_mirrors(self):
        cases=json_file("pilot/commit-windows.json")
        self.assertEqual([len(j["records"]) for j in cases],[12,11,5,3,1])
        a,b=cases[:2]
        self.assertEqual(a["records"][0]["parents"],[b["head"]])
        self.assertEqual(a["records"][1:],b["records"])
        for case in cases:
            self.assertEqual(case["head"],case["records"][0]["sha"])
            self.assertEqual(case["permalink"],commit_log.commit_url(case["repository"],case["head"],case["window"]))

    def test_synthetic_replay(self):
        out=subprocess.check_output([sys.executable,"-B",str(ROOT/"pilot/replay.py")],cwd=ROOT)
        self.assertEqual(json.loads(out),json_file("pilot/replay.json"))

    def test_legacy_attempt_does_not_clear_release(self):
        args=[sys.executable,"-B","-X","utf8",str(SCRIPTS/"bench.py"),"check","pilot/dryrun/after/record.json",
              "--plan","pilot/dryrun/after/preregistered.json","--previous","pilot/dryrun/record.json",
              "--full-review"]
        p=subprocess.run(args,cwd=ROOT,encoding="utf-8",capture_output=True)
        self.assertEqual(p.returncode,1,p.stderr)
        self.assertIn("A01",p.stdout)
        self.assertIn("必答遗漏 5",p.stdout)
        self.assertIn("P0 遗漏 30",p.stdout)


if __name__=="__main__":
    unittest.main()
