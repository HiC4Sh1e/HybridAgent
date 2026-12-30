import importlib.util
import io
import json
import stat
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


SKILL = Path(__file__).resolve().parents[1] / "ascend-serving-eval"
REQUIRED = ["B07", "B10", "R01", "R02", "R03"]
FULL_IDS = "A01,B01,B07,B10,R01,R02,R03,P01,G01,S01"
spec = importlib.util.spec_from_file_location("bench", SKILL / "scripts" / "bench.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


class BenchTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.record = self.root / "实验" / "记录.json"
        self.questions = self.root / "questions.json"
        self.cards = [
            dict(id=f"{g}{i:02}", category="样例组", title=f"题目{g}{i}",
                 required=f"{g}{i:02}" in REQUIRED,
                 priority="P0" if i == 1 and g != "E" else "P1", when="适用时机", question=f"正文{g}{i}？")
            for g, n in bench.GROUPS.items() for i in range(1, n + 1)
        ]
        self.questions.write_text(json.dumps(self.cards), encoding="utf-8")
        mock = patch.object(bench, "QUESTIONS", self.questions)
        mock.start()
        self.addCleanup(mock.stop)

    def cli(self, *args, code=0):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            actual = bench.main([str(arg) for arg in args])
        self.assertEqual(actual, code, out.getvalue())
        return out.getvalue()

    def prepare(self, ids="A01"):
        self.cli("init", "--ids", ids, "--out", self.record)
        self.run_data = json.loads(self.record.read_text(encoding="utf-8"))
        self.run_data["scope"].update(model="模型甲", hardware="单卡", workload="并发 4",
                                      slo="首 token 低于 200 ms", revision="v1")
        self.report = self.record.parent / "数据" / "结果.csv"
        self.report.parent.mkdir()
        self.report.write_text("ttft_ms\n110\n", encoding="utf-8")
        for row in self.run_data["results"]:
            row.update(status="pass", criterion="首 token 低于 200 ms", observation="110 ms",
                       output_tokens=1024, evidence=["数据/结果.csv"])
        return self.run_data["results"]

    def check(self, code=2):
        self.record.write_text(json.dumps(self.run_data), encoding="utf-8")
        return self.cli("check", self.record, code=code)

    def complete(self, ids):
        rows=self.prepare(ids)
        self.plan=self.record.parent/"initial.json"
        plan=json.loads(json.dumps(self.run_data))
        for r in plan["results"]:
            r.update(status="pending", observation="", evidence=[], output_tokens=None)
        self.plan.write_text(json.dumps(plan), encoding="utf-8")
        return rows

    def thorough(self, code):
        self.record.write_text(json.dumps(self.run_data), encoding="utf-8")
        return self.cli("check", self.record, "--all-questions", "--plan", self.plan, code=code)

    def test_all_questions_and_plan_required(self):
        self.complete(FULL_IDS)
        self.check(0)
        self.cli("check", self.record, "--all-questions", code=2)
        self.assertIn("全库遗漏 60",self.thorough(1))

    def test_complete_and_evidenced_block(self):
        rows=self.complete(",".join(x.split("\t")[0] for x in self.cli("list").splitlines()))
        self.assertIn("材料齐备 70/70",self.thorough(0))
        rows[0].update(status="blocked", reason="缺少设备", reopen_when="设备就绪")
        self.assertIn("材料齐备 70/70",self.thorough(1))
        rows[0].update(observation="")
        self.assertIn("评审材料待补 1 A01",self.thorough(1))

    def test_complete_missing_reopen_or_evidence(self):
        rows=self.complete(FULL_IDS)
        rows[0].update(status="fail", reason="结果与预期不符")
        rows[1].update(status="blocked", reason="缺少目标设备", evidence=[])
        self.assertIn("评审材料待补 2 A01 B01",self.thorough(1))

    def test_select_and_ask(self):
        self.assertEqual(len(self.cli("list").splitlines()), 70)
        out = self.cli("list", "--group", "B", "--priority", "P0", "--ids", "B02,A01,B01")
        self.assertEqual(out.splitlines(), ["B01\tP0\t样例组\t题目B1"])
        out = self.cli("ask", "--ids", "B02,A01")
        self.assertLess(out.index("正文B2"), out.index("正文A1"))
        self.assertIn("适用时机", out)
        self.assertNotIn("A02", out)
        self.assertNotIn("正文A2", out)

    def test_invalid_selection(self):
        for args in (["--ids", "A00"], ["--ids", "B02,B02"], ["--ids", ""],
                     ["--ids", "A01", "--group", "R"], ["--priority", "P3"]):
            with self.subTest(args=args):
                self.cli("list", *args, code=2)

    def test_required_filters(self):
        out = self.cli("list", "--required")
        self.assertEqual([line.split()[0] for line in out.splitlines()], REQUIRED)
        out = self.cli("ask", "--required", "--group", "B", "--ids", "B10,A01,B07,R03")
        self.assertLess(out.index("正文B10"), out.index("正文B7"))
        self.assertEqual(out.count("每轮必答"), 2)
        self.assertNotIn("正文A1", out)
        self.assertNotIn("正文R3", out)
        self.cli("init", "--required", "--priority", "P0", "--out", self.record)
        self.assertEqual(json.loads(self.record.read_bytes())["ids"], ["R01"])
        self.cli("list", "--required", "--group", "A", code=2)

    def test_required_flags_and_legacy_cards(self):
        for value in (0, None, "false", True):
            self.cards[0]["required"] = value
            self.questions.write_text(json.dumps(self.cards), encoding="utf-8")
            self.cli("list", "--required", code=2)
        self.cards[0].pop("required")
        self.questions.write_text(json.dumps(self.cards), encoding="utf-8")
        self.cli("list", code=2)
        for card in self.cards[1:]:
            card.pop("required")
        self.questions.write_text(json.dumps(self.cards), encoding="utf-8")
        out = self.cli("list", "--required")
        self.assertEqual([line.split()[0] for line in out.splitlines()], REQUIRED)

    def test_local_check_reports_omissions_without_failing(self):
        self.prepare("A01,B07")
        out = self.check(0)
        self.assertIn("必答覆盖 1/5", out)
        self.assertIn("必答遗漏 4 B10 R01 R02 R03", out)
        self.assertIn("P0 未解决 0", out)
        out = self.cli("check", "--full-review", self.record, code=1)
        self.assertIn("整轮复核未解决 8", out)  # R01 同时属于必答题和 P0。
        self.assertIn("P0 未解决 5", out)

    def test_full_review_requires_each_p0(self):
        self.prepare(",".join(REQUIRED))
        self.check(0)
        out = self.cli("check", self.record, "--full-review", code=1)
        self.assertIn("必答遗漏 0", out)
        self.assertIn("P0 遗漏 5", out)
        self.assertIn("P0 未解决 5 A01 B01 P01 G01 S01", out)

    def test_full_review_requires_mandatory_even_outside_p0(self):
        self.prepare(FULL_IDS.replace("B10,", ""))
        self.check(0)
        out = self.cli("check", self.record, "--full-review", code=1)
        self.assertIn("P0 遗漏 0", out)
        self.assertIn("整轮复核未解决 1", out)
        self.assertIn("其他未解决 1 B10", out)

    def test_full_review_skip_and_evidence(self):
        rows = {row["id"]: row for row in self.prepare(FULL_IDS)}
        skip = dict(status="skipped", reason="未启用该协议", reopen_when="启用时复测")
        rows["A01"].update(skip)  # 普通 P0 可按适用条件跳过。
        rows["R01"].update(skip)
        out = self.check(0)
        self.assertIn("必答跳过 1 R01", out)
        out = self.cli("check", self.record, "--full-review", code=1)
        self.assertIn("P0 未解决 1 R01", out)
        self.assertIn("已有通过或失败判定 4/5", out)
        rows["R01"].update(status="pass", observation="基线已达标，保留现有路径", evidence=[])
        self.check(1)
        out = self.cli("check", self.record, "--full-review", code=1)
        self.assertIn("已有通过或失败判定 4/5", out)
        rows["R01"]["evidence"] = ["数据/结果.csv"]
        self.check(0)
        out = self.cli("check", self.record, "--full-review")
        self.assertIn("已有通过或失败判定 5/5", out)
        self.assertIn("整轮复核未解决 0", out)

    def test_reject_unexpected_card_content(self):
        self.cards[0]["answer"] = "隐藏答案"
        self.questions.write_text(json.dumps(self.cards), encoding="utf-8")
        self.assertNotIn("隐藏答案", self.cli("ask", code=2))

    def test_template_and_exclusive_write(self):
        self.cli("init", "--ids", "B02,A01", "--out", self.record)
        contents = self.record.read_bytes()
        run = json.loads(contents)
        self.assertEqual(run["ids"], ["B02", "A01"])
        self.assertEqual(run["scope"]["benchmark_output_tokens"], 1024)
        self.assertEqual([r["status"] for r in run["results"]], ["pending", "pending"])
        self.cli("init", "--out", self.record, code=2)
        self.assertEqual(contents, self.record.read_bytes())
        self.assertIn("实验范围", self.cli("check", self.record, code=2))

    def test_p0_unresolved(self):
        fail, blocked, pending, passed = self.prepare("A01,B01,R02,S01")
        fail.update(status="fail", observation="230 ms")
        blocked.update(status="blocked", reason="未获得测试记录", evidence=[])
        pending.update(status="pending", evidence=[])
        out = self.check(1)
        self.assertIn("P0 未解决 2 A01 B01", out)
        for count in ("通过 1", "失败 1", "受阻 1", "待评 1"):
            self.assertIn(count, out)
        self.assertNotIn(passed["id"], out)

    def test_skip_requires_explanation_reopen_condition_and_evidence(self):
        row, = self.prepare()
        row.update(status="skipped", criterion="", observation="", output_tokens=None)
        self.check()
        row.update(reason="部署清单未启用该协议")
        self.check()
        row.update(reopen_when="启用该协议时")
        self.assertIn("不适用 1", self.check(0))
        row.update(evidence=[])
        self.assertIn("受阻 1", self.check(1))

    def test_missing_evidence_blocks_claim(self):
        row, = self.prepare()
        self.report.write_bytes(b"")
        for status in ("pass", "fail"):
            for value in ([], ["未找到"], ["数据"], ["数据/结果.csv"]):
                row.update(status=status, evidence=value)
                self.assertIn("受阻 1", self.check(1))

    def test_untrusted_paths(self):
        row, = self.prepare()
        for path in ("../questions.json", r"..\questions.json", "/tmp/a", r"C:\a", r"\\host\share",
                     "C:foo", "NUL", "a:stream", "记录.json", "不存在/../foo", "", 0):
            with self.subTest(path=path):
                row.update(evidence=[path])
                self.check()

    def test_link_escape(self):
        row, = self.prepare()
        try:
            (self.record.parent / "link").symlink_to(self.questions)
        except OSError:
            # 部分 Windows 环境不允许创建链接，模拟 lstat 返回的类型。
            link = SimpleNamespace(st_mode=stat.S_IFLNK)
            with patch.object(Path, "lstat", return_value=link), self.assertRaises(ValueError):
                bench.evidence_exists("link", self.record)
        else:
            row.update(evidence=["link"])
            self.check()
        junction = SimpleNamespace(st_mode=stat.S_IFDIR,
                                   st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        with patch.object(Path, "lstat", return_value=junction), self.assertRaises(ValueError):
            bench.evidence_exists("junction/结果.csv", self.record)

    def test_bad_json(self):
        self.record.parent.mkdir()
        self.record.write_text('{"ids":["A01"],"ids":["A02"]}', encoding="utf-8")
        self.assertIn("字段重复", self.cli("check", self.record, code=2))
        self.record.write_bytes(b"\xff")
        self.assertIn("UTF-8", self.cli("check", self.record, code=2))

    def test_bad_rows_and_types(self):
        row, = self.prepare()
        for invalid in ([], [row, row], [{}], [dict(row, id="A02")], [dict(row, id="X01")],
                        [dict(row, status=[])], [dict(row, status="ok")], [dict(row, criterion=1)],
                        [dict(row, evidence="结果.csv")], [dict(row, observation="待填写")],
                        [dict(row, status="blocked", reason="")]):
            self.run_data["results"] = invalid
            self.check()
        self.run_data["results"] = [row]
        for field, value in (("revision", "TBD"), ("slo", []), ("benchmark_output_tokens", 512)):
            with patch.dict(self.run_data["scope"], {field: value}):
                self.check()
        self.run_data["ids"] = ["A01", "A01"]
        self.check()

    def test_long_request_cannot_claim_partial_success(self):
        row, = self.prepare()
        self.run_data["scope"]["benchmark_output_tokens"] = 32768
        self.check()
        row.update(output_tokens=32768)
        self.check(0)
        row.update(output_tokens=32769)
        self.check()

    def test_previous_and_preregistered_criteria(self):
        row, other = self.prepare("A01,B01")
        previous = self.record.with_name("previous.json")
        plan = self.record.with_name("plan.json")
        other.update(status="blocked", reason="尚未到货")
        row.update(status="fail", observation="复现超时")
        previous.write_text(json.dumps(self.run_data), encoding="utf-8")
        self.run_data["results"] = [row]
        self.run_data["ids"] = ["A01"]
        row.update(status="pending", observation="", evidence=[])
        plan.write_text(json.dumps(self.run_data), encoding="utf-8")
        row.update(status="pass", observation="120 ms", evidence=["数据/结果.csv"])
        self.check(0)
        self.cli("check", self.record, "--plan", plan)
        out = self.cli("check", self.record, "--previous", previous, "--plan", plan, code=1)
        self.assertIn("P0 未解决 1 B01",out)
        out = self.cli("check", self.record, "--full-review", "--previous", previous, "--plan", plan, code=1)
        self.assertIn("P0 未解决 5", out)  # 上轮遗留 B01 和本轮遗漏 B01 只算一次。
        self.assertIn("整轮复核未解决 9", out)
        row["criterion"]="改判据"
        self.check(0)
        self.cli("check", self.record, "--plan", plan, code=2)
        self.cli("check", self.record, "--previous", previous, code=2)

    def test_short_output(self):
        row, = self.prepare()
        self.assertIn("不能据此判定生产验收通过", self.check(0))
        for length in (True, -1, 12.5, 128):
            row.update(output_tokens=length)
            self.check()
        row.update(output_exception="natural_eos")
        self.check()
        row.update(reason="模型返回停止标记")
        self.check(0)
        row.update(output_tokens=0, output_exception="negative_case", reason="非法输入被拒绝")
        self.check(0)
        row.update(output_exception="other")
        self.check()


if __name__ == "__main__":
    unittest.main()
