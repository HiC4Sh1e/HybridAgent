import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import patch


script = Path(__file__).resolve().parents[1] / "pilot" / "metrics.py"
spec = importlib.util.spec_from_file_location("metrics", script)
metrics = importlib.util.module_from_spec(spec)
spec.loader.exec_module(metrics)


class MetricsTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(metrics.INPUT.read_text(encoding="utf-8"))
        self.report = metrics.evaluate(self.data)

    def test_tail_is_hidden_by_mean(self):
        stats = self.report["request_tpot_ms"]
        self.assertEqual(stats["n"], 11)
        self.assertAlmostEqual(stats["mean"], (9 * 4 + 12 + 24) / 11)
        self.assertEqual([stats[k] for k in ("p50", "p90", "p99")], [4, 12, 24])
        self.assertTrue(self.report["mean_hides_tail"])
        self.assertEqual(self.report["worst_tpot_request_ids"], ["r11"])
        self.assertIn("小样本", self.report["warning"])
        self.assertEqual(metrics.distribution([8, 4])["p50"], 4)
        self.data["slo"]["tpot_ms"] = 24
        self.assertFalse(metrics.evaluate(self.data)["mean_hides_tail"])

    def test_pooled_denominators(self):
        pooled = self.report["pooled"]
        d = pooled["decode"]
        self.assertAlmostEqual(pooled["token_weighted_tpot_ms"], 248 / 48)
        self.assertEqual(d["itl_ms"], 248 / 20)
        self.assertEqual(d["tokens_per_round"], 48 / 20)
        self.assertEqual(d["acceptance"], 28 / 35)
        self.assertEqual((d["model_ms"], d["residual_ms"]), (186, 62))
        self.assertEqual(self.report["packet_gap_ms"]["n"], 14)
        for x in self.report["completed"].values():
            if x["output_tokens"] > 1:
                d = x["decode"]
                self.assertAlmostEqual(d["itl_ms"] / d["tokens_per_round"], x["tpot_ms"])
                self.assertAlmostEqual(d["model_ms_per_token"] + d["residual_ms_per_token"], x["tpot_ms"])

    def test_packets_do_not_determine_rounds(self):
        a, b = (self.report["completed"][k] for k in ("r02", "r03"))
        self.assertEqual(a["packet_gaps_ms"], b["packet_gaps_ms"])
        self.assertEqual((a["decode"]["itl_ms"], b["decode"]["itl_ms"]), (4, 16))
        self.assertIsNone(a["decode"]["acceptance"])
        del self.data["requests"][1]["rounds"]
        result = metrics.evaluate(self.data)
        self.assertIsNone(result["completed"]["r02"]["decode"])
        self.assertIsNone(result["pooled"]["decode"])
        self.assertEqual(result["request_tpot_ms"], self.report["request_tpot_ms"])

    def test_unknown_model_time_does_not_inflate_residual(self):
        self.data["requests"][1]["rounds"][0][-1] = None
        result = metrics.evaluate(self.data)
        self.assertIsNone(result["completed"]["r02"]["decode"]["model_ms"])
        self.assertIsNone(result["pooled"]["decode"]["residual_ms"])
        self.assertEqual(result["pooled"]["decode"]["itl_ms"], 248 / 20)

    def test_single_token_and_empty_distribution(self):
        self.data.pop("probe")
        self.data["requests"] = [self.data["requests"][11]]
        result = metrics.evaluate(self.data)
        single = result["completed"]["r12"]
        self.assertTrue(single["qualified"])
        self.assertEqual(result["single_token_excluded"], 1)
        self.assertIsNone(single["tpot_ms"])
        self.assertIsNone(single["decode"]["itl_ms"])
        self.assertEqual(result["request_tpot_ms"]["n"], 0)
        self.assertIsNone(result["request_tpot_ms"]["p99"])
        self.assertIsNone(result["pooled"]["token_weighted_tpot_ms"])
        self.assertFalse(result["mean_hides_tail"])
        del self.data["requests"][0]["natural_eos"]
        with self.assertRaises(ValueError):
            metrics.evaluate(self.data)

    def test_speculation_cost_and_clipped_drafts(self):
        comparison = self.report["comparison_outside_window"]
        a = self.report["completed"][comparison["baseline_id"]]
        b = comparison["probe"]
        self.assertTrue(comparison["higher_acceptance_but_slower"])
        self.assertEqual((a["tpot_ms"], b["tpot_ms"]), (4, 6))
        self.assertEqual((a["decode"]["acceptance"], b["decode"]["acceptance"]), (.5, 1))
        self.assertEqual((a["decode"]["tokens_per_round"], b["decode"]["tokens_per_round"]), (2, 4))
        self.assertEqual((a["decode"]["itl_ms"], b["decode"]["itl_ms"]), (8, 24))
        self.assertEqual(b["decode"]["trimmed_accepted"], 1)
        self.assertEqual(comparison["itl_then_yield_delta_ms"], [8, -6])
        self.assertEqual(comparison["yield_then_itl_delta_ms"], [-2, 4])
        self.assertEqual(comparison["interaction_ms"], -4)
        self.data["probe"]["output_id"] = "different"
        with self.assertRaises(ValueError):
            metrics.evaluate(self.data)

    def test_window_joint_slo_and_card_budget(self):
        result = self.report
        self.assertEqual(result["arrivals"], 17)
        self.assertEqual(result["counts"], dict(completed=12, rejected=1, failed=1,
                                                cancelled=1, timeout=1, in_flight=1))
        self.assertEqual(result["completed"]["r07"]["missed"], ["incorrect"])
        self.assertEqual(result["completed"]["r08"]["missed"], ["ttft_ms"])
        self.assertEqual(result["completed"]["r09"]["missed"], ["max_packet_gap_ms"])
        self.assertEqual(result["completed"]["r11"]["missed"], ["tpot_ms", "max_packet_gap_ms"])
        self.assertEqual(result["qualified_fraction"], 7 / 17)
        self.assertEqual(result["qualified_requests_per_card_s"], 7 / (2 * 2))
        self.assertEqual(result["qualified_output_tokens_per_card_s"], 35 / (2 * 2))
        self.data["allocated_cards"] = 4
        self.assertEqual(metrics.evaluate(self.data)["qualified_output_tokens_per_card_s"], 35 / 8)

    def test_mfu_requires_matching_basis(self):
        self.assertEqual(self.report["mfu"]["fraction"], .25)
        for invalid in (dict(peak_precision="FP8"), dict(definition="unknown"), dict(window_ms=1000),
                        dict(allocated_cards=8), dict(dense_peak_flops_per_card_s=0), dict(useful_decode_flops=None)):
            with self.subTest(invalid=invalid), patch.dict(self.data["mfu"], invalid):
                self.assertIsNone(metrics.utilization(self.data)["fraction"])
        del self.data["mfu"]
        self.assertIsNone(metrics.utilization(self.data)["fraction"])

    def test_bad_inputs(self):
        row = self.data["requests"][1]
        for invalid in (dict(status="lost"), dict(id="r01"), dict(submit_ms=2000), dict(submit_ms=1944),
                        dict(correct=1), dict(packets=[[40, 2], [56, 3]]), dict(packets=[[40, 1], [30, 4]]),
                        dict(packets=[[40, 1], [float("nan"), 4]]), dict(rounds=[[3, 4, 0, 0, 12]]),
                        dict(rounds=[[3, 3, 0, 1, 17]]), dict(rounds=[[3, 3, 0, 0, 12]])):
            with self.subTest(invalid=invalid), patch.dict(row, invalid), self.assertRaises(ValueError):
                metrics.evaluate(self.data)
        for invalid in (dict(allocated_cards=True), dict(window_ms=0), dict(synthetic=False)):
            with self.subTest(invalid=invalid), patch.dict(self.data, invalid), self.assertRaises(ValueError):
                metrics.evaluate(self.data)


if __name__ == "__main__":
    unittest.main()
