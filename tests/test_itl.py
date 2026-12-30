"""Constructed CPU traces. No inference or blind-panel result."""
import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/ascend-serving-eval/scripts"))
import bench
from itl import analyze


def run(y=1, wall=3000, model=2000, target=1500):
    # microseconds in fixtures, nanoseconds on disk
    return dict(round_source="active_model", quality_ok=True, first_count=1, plan="same",
                rounds=[[wall*1000, model*1000, target*1000, 3 if y > 1 else 0, y-1, 1, 0, y]
                        for _ in range(1024//y)],
                packets=[[wall*1000, y] for _ in range(1024//y)])


def data(old=None, new=None):
    return dict(output_tokens=1025, limit=0.02, pairs=[
        dict(kind="service", id="a", base=old or run(), candidate=new or run()),
        dict(kind="fixed", id="a", base=run(), candidate=run())])


class ITLTests(unittest.TestCase):
    def test_yield_masks_slowdown(self):
        result = analyze(data(run(2), run(4, 5000, 4000, 3000)))
        r = result["requests"][0]
        self.assertEqual((r["base"]["tpot_ms"], r["candidate"]["tpot_ms"]), (1.5, 1.25))
        self.assertEqual(r["candidate"]["acceptance"], 1)
        self.assertEqual(r["candidate"]["itl_ms"]["mean"], 5)
        self.assertTrue(result["review"][0]["masked_by_tpot"])
        d = r["change"]
        self.assertAlmostEqual(d["round_effect_ms"] + d["yield_effect_ms"], d["tpot_ms"])

    def test_lower_wait_masks_model(self):
        flags = analyze(data(new=run(1, 2800, 2400)))["review"][0]
        self.assertTrue(flags["masked_by_tpot"])
        self.assertEqual(flags["metrics"], ["model_ms_mean", "model_ms_p99"])

    def test_faster_draft_masks_target(self):
        flags = analyze(data(new=run(1, 2700, 1950, 1800)))["review"][0]
        self.assertEqual(flags["metrics"], ["target_ms_mean", "target_ms_p99"])

    def test_tail_only(self):
        b = run()
        for i in range(1024):
            delta = 6300000 if i % 64 == 0 else -100000
            b["rounds"][i][0] += delta
            b["packets"][i][0] += delta
        r = analyze(data(new=b))
        self.assertEqual(r["requests"][0]["change"]["tpot_ms"], 0)
        self.assertEqual(r["review"][0]["metrics"], ["itl_ms_p99"])

    def test_true_speedup(self):
        r = analyze(data(new=run(1, 2500, 1600, 1250)))
        self.assertFalse(r["review"])
        self.assertIsNone(r["requests"][0]["candidate"]["acceptance"])

    def test_packets_are_not_rounds(self):
        b = run()
        b["packets"] = [[6000000, 2] for _ in range(512)]
        r = analyze(data(new=b))["requests"][0]["candidate"]
        self.assertEqual((r["packet_ms"]["mean"], r["itl_ms"]["mean"]), (6, 3))
        del b["rounds"]
        with self.assertRaises(ValueError):
            analyze(data(new=b))

    def test_missing_or_invalid_observation(self):
        for key, v in (("first_count", 2), ("quality_ok", False), ("round_source", "packets"),
                       ("rounds", []), ("packets", [[1, 1024]])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                analyze(data(new={**run(), key: v}))

    def test_workload_and_counts(self):
        for idx in (0, 1, 2, 4, 7):
            d = data()
            d["pairs"][1]["candidate"]["rounds"][0][idx] = 9999999
            with self.subTest(index=idx), self.assertRaises(ValueError):
                analyze(d)
        d = data()
        d["pairs"][1]["candidate"]["plan"] = "different"
        with self.assertRaises(ValueError):
            analyze(d)

    def test_low_required_for_speculative_fixed(self):
        d = data(run(2), run(4))
        d["pairs"][1].update(base=run(2), candidate=run(2))
        with self.assertRaises(ValueError):
            analyze(d)
        d["pairs"].append(dict(kind="low", id="a", base=run(), candidate=run()))
        self.assertFalse(analyze(d)["review"])

    def test_tpot_only_full_review_before_and_after(self):
        # Same insufficient evidence for every P0. Compare tooling, not expert quality.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tpot.txt").write_text("only TPOT = 1.25 ms")
            for edition, expected in (("history/HybridInfer-Panel3/skills", 0), ("skills", 1)):
                cli = [sys.executable, "-B", str(ROOT / edition / "ascend-serving-eval/scripts/bench.py")]
                path = root / f"record{expected}.json"
                subprocess.run(cli + ["init", "--priority", "P0", "--out", str(path)],
                               check=True, capture_output=True)
                form = bench.read_json(path)
                form["scope"] = {**dict.fromkeys(bench.SCOPE, "paired"), "benchmark_output_tokens": 1025}
                for row in form["results"]:
                    row.update(criterion="itl_limit=0.02 compare", status="pass", observation="lower",
                               output_tokens=1025, evidence=["tpot.txt"])
                path.write_text(json.dumps(form))
                result = subprocess.run(cli + ["check", str(path), "--full-review"], capture_output=True)
                self.assertEqual(result.returncode, expected, result.stdout)
                if expected:
                    self.assertIn(b"R13", result.stdout)
                    self.assertIn(b"R14", result.stdout)

    def test_weighted_rounds_and_acceptance(self):
        d = data(run(2), run(2))
        d["pairs"].append(dict(kind="service", id="b", base=run(4, 6000), candidate=run(4, 6000)))
        row = analyze(d)["by_load"]["service"]["candidate"]
        self.assertEqual(row["itl_ms"]["mean"], 4.5)
        self.assertEqual(row["weighted_ms"]["itl_ms"], 4)
        self.assertAlmostEqual(row["acceptance"], 5/9)

    def test_cli_evidence_and_preregistration(self):
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            root = Path(tmp)
            path, plan, trace = [root / name for name in ("record.json", "plan.json", "pair.itl.json")]
            self.assertEqual(bench.main(["init", "--ids", "R13,R14", "--out", str(path)]), 0)
            form = bench.read_json(path)
            form["scope"] = {**dict.fromkeys(bench.SCOPE, "paired"), "benchmark_output_tokens": 1025}
            for row in form["results"]:
                row["criterion"] = "itl_limit=0.02 compare"
            plan.write_text(json.dumps(form))
            args = ["check", str(path), "--plan", str(plan)]
            (root / "tpot.txt").write_text("1.25")
            for row in form["results"]:
                row.update(status="pass", observation="lower", output_tokens=1025, evidence=["tpot.txt"])
            path.write_text(json.dumps(form))
            self.assertEqual(bench.main(args), 1)
            for row in form["results"]:
                row["evidence"].append(trace.name)
            path.write_text(json.dumps(form))
            for payload, expected in ((data(), 0), (data(run(2), run(4, 5000)), 1), ({}, 2)):
                trace.write_text(json.dumps(payload))
                self.assertEqual(bench.main(["itl", str(trace)]), expected)
                self.assertEqual(bench.main(args), expected)
            trace.write_text(json.dumps({**data(), "limit": 0.5}))
            self.assertEqual(bench.main(args), 2)
