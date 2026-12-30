"""昇腾推理服务场景评测

  python bench.py list [筛选条件]
  python bench.py ask  [筛选条件]
  python bench.py init [筛选条件] --out 实验目录/记录.json
  python bench.py itl 文件.itl.json
  python bench.py check 实验目录/记录.json [--full-review | --all-questions] [--plan 预登记.json] [--previous 上轮记录.json]

可用 --ids A01,B02 指定顺序，--group A 指定组，--priority P0 指定优先级。
--required 仅选每轮必答题。筛选条件取交集，默认选择全部题目。
ask 仅输出给作答者看的题面。普通 check 会列出必答遗漏，允许局部检查。
check --full-review 要求选齐 P0 和必答题，必答题不可跳过。遗漏或未解决时返回 1。
check --all-questions 要求 --plan，另核对全库覆盖与受阻项的已有证据和重开条件。
init 新建记录，check 核对选题、记录和文件，复算 R13、R14 通过证据，不判定生产验收。
"""

import argparse
import json
import re
import stat
import sys
from collections import Counter
from pathlib import Path, PureWindowsPath


QUESTIONS = Path(__file__).resolve().parents[1] / "references" / "questions.json"
GROUPS = {"A": 8, "B": 14, "R": 16, "P": 10, "G": 10, "S": 10, "E": 6}
REQUIRED_IDS = {"B07", "B10", "R01", "R02", "R03", "R13", "R14"}
PRIORITIES = ("P0", "P1", "P2")
DEVICE = re.compile(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]", re.I)
STATUS = {"pending": "待评", "pass": "通过", "fail": "失败", "skipped": "不适用", "blocked": "受阻"}
SCOPE = {"model": "", "hardware": "", "workload": "", "slo": "", "revision": "",
         "benchmark_output_tokens": 1024}
ROW = {"status": "pending", "criterion": "", "observation": "", "evidence": [],
       "reason": "", "reopen_when": "", "output_tokens": None, "output_exception": ""}
GUIDE = """请填写 scope 中的模型、硬件、负载、服务目标和版本。保留 ids 选题清单。
每题初始为 pending。判定 pass 或 fail 时填写 criterion 判据和 observation 实测结果。
不适用填 skipped，说明 reason 理由和 reopen_when 重新评测条件。缺证据填 blocked 并写明 reason。
整轮复核时，必答题即使不实施某方案，也要在 observation 中说明取舍并提供证据。
通过、失败和不适用均须填写 evidence，列出相对记录目录的非空证据文件路径。
R13、R14 通过时各引用一个 .itl.json，可共用。判据中写明相对容差 itl_limit=0.02 等，参阅 references/itl.md。
基准测试的目标输出至少为 1024 个 token。实测长度填 output_tokens，非生成项保留 null。
短于指定目标时，output_exception 仅允许 natural_eos 或 negative_case，并在 reason 中说明。"""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"JSON 字段重复 {key}")
        result[key] = value
    return result


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)


def filled(value):
    if not isinstance(value, str):
        return False
    text = value.strip().lower()
    return text not in {
        "", "-", "...", "…", "?", "？", "todo", "tbd", "n/a", "null", "none", "xxx",
        "unknown", "placeholder", "占位", "占位符", "待填", "待填写", "待补", "待补充",
        "未知", "未填写", "无", "不适用",
    } and not re.fullmatch(r"<[^<>]+>|\[(?:待|todo|tbd).*]", text)


def load_cards():
    data = read_json(QUESTIONS)
    fields = {"id", "category", "title", "priority", "when", "question"}
    require(isinstance(data, list), "题库应为数组")
    # 旧版题库完全没有 required，按固定题号补齐。新版逐题核验，避免漏标。
    legacy = all(isinstance(card, dict) and "required" not in card for card in data)
    expected_fields = fields if legacy else fields | {"required"}
    cards = {}
    for card in data:
        require(isinstance(card, dict) and card.keys() == expected_fields
                and all(filled(card[k]) for k in fields), "题库字段缺失、无效或多余")
        key = card["id"]
        require(key not in cards, f"题库编号重复 {key}")
        require(card["priority"] in PRIORITIES, f"{key} 优先级无效")
        if legacy:
            card["required"] = key in REQUIRED_IDS
        require(card["required"] is (key in REQUIRED_IDS), f"{key} 必答标记无效")
        cards[key] = card
    expected = {f"{g}{i:02}" for g, n in GROUPS.items() for i in range(1, n + 1)}
    require(cards.keys() == expected, f"题库缺失或多出编号 {sorted(expected ^ cards.keys())}")
    return cards


def validate_ids(ids, cards):
    require(isinstance(ids, list) and ids, "选题清单必须是非空数组")
    seen = set()
    for key in ids:
        require(isinstance(key, str) and key in cards, f"未知题号 {key}")
        require(key not in seen, f"题号重复 {key}")
        seen.add(key)


def select(cards, args):
    ids = list(cards) if args.ids is None else [
        key.strip() for value in args.ids for key in value.split(",")]
    validate_ids(ids, cards)
    chosen = [key for key in ids if (args.group is None or key.startswith(args.group))
              and (args.priority is None or cards[key]["priority"] == args.priority)
              and (not args.required or cards[key]["required"])]
    require(chosen, "没有符合全部条件的题目")
    return chosen


def evidence_exists(name, record):
    # 逐段检查，避免跟随符号链接或 Windows 目录联接访问实验目录外的文件。
    require(filled(name), "证据路径不能为空或占位符")
    rel = PureWindowsPath(name)
    require(rel.parts and not rel.anchor and ".." not in rel.parts and ":" not in name,
            f"证据须使用相对路径 {name!r}")
    for part in rel.parts:
        require(not part.endswith((".", " ")) and not DEVICE.fullmatch(part.split(".")[0].rstrip())
                and not re.search(r'[<>"|?*\x00-\x1f]', part), f"证据路径无效 {name!r}")
    path = record.parent
    for part in rel.parts:
        path /= part
        try:
            info = path.lstat()
        except (FileNotFoundError, NotADirectoryError):
            return False
        require(not stat.S_ISLNK(info.st_mode)
                and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                f"证据路径不能经过链接 {name!r}")
    require(not path.samefile(record), "记录自身不能作为证据")
    return stat.S_ISREG(info.st_mode) and info.st_size > 0


def result_status(row, record, target):
    key = row["id"]
    status = row["status"]
    require(isinstance(status, str) and status in STATUS, f"{key} 状态无效")
    for field in ("criterion", "observation", "reason", "reopen_when"):
        require(row[field] == "" or filled(row[field]), f"{key} 请修正 {field}")
    if status in ("pass", "fail"):
        require(row["criterion"] and row["observation"], f"{key} 需要判据和实测结果")
    if status in ("skipped", "blocked"):
        require(row["reason"], f"{key} 需要填写理由")
    if status == "skipped":
        require(row["reopen_when"], f"{key} 需要重新评测条件")
    length, exception = row["output_tokens"], row["output_exception"]
    require(length is None or (type(length) is int and length >= 0), f"{key} 实测长度无效")
    if length is not None and length != target:
        require(length < target and exception in ("natural_eos", "negative_case") and row["reason"],
                f"{key} 输出数量与目标不符，短输出必须注明例外类型及理由")
    else:
        require(exception == "", f"{key} 仅短输出可填写例外类型")
    files = row["evidence"]
    require(isinstance(files, list), f"{key} 证据必须是路径数组")
    missing = [name for name in files if not evidence_exists(name, record)]
    if missing or (not files and status in ("pass", "fail", "skipped")):
        print(f"{key} 证据缺失或为空，按受阻计入", *missing)
        return "blocked"
    if key in ("R13", "R14") and status == "pass":
        from itl import analyze
        sources = [name for name in files if name.endswith(".itl.json")]
        bounds = re.findall(r"(?<![a-zA-Z0-9_])itl_limit=(0(?:\.[0-9]+)?)(?=$|[\s，。,])", row["criterion"])
        if len(sources) != 1 or len(bounds) != 1 or length != target:
            print(f"{key} 缺少唯一逐轮证据、判据容差或完整定长样本")
            return "blocked"
        path = record.parent.joinpath(*PureWindowsPath(sources[0]).parts)
        report = analyze(read_json(path), target)
        require(report["limit"] == float(bounds[0]), f"{key} 证据与判据容差不同")
        if report["review"]:
            print(f"{key} 存在独立退化，需复核", report["review"])
            return "blocked"
    return status


def read_run(record, cards):
    run = read_json(record)
    require(isinstance(run, dict) and run.keys() == {"scope", "ids", "results"}, "记录顶层字段无效")
    scope, ids, rows = run["scope"], run["ids"], run["results"]
    validate_ids(ids, cards)
    require(isinstance(scope, dict) and scope.keys() == SCOPE.keys(), "实验范围字段无效")
    target = scope["benchmark_output_tokens"]
    require(type(target) is int and target >= 1024, "基准测试目标输出至少为 1024 个 token")
    require(isinstance(rows, list), "结果应为数组")
    for row in rows:
        require(isinstance(row, dict) and row.keys() == ROW.keys() | {"id"}, "结果行字段无效")
    keys = [row["id"] for row in rows]
    validate_ids(keys, cards)
    require(set(keys) == set(ids), f"结果与选题清单不符 {sorted(set(keys) ^ set(ids))}")
    statuses = {row["id"]: result_status(row, record, target) for row in rows}
    missing = [k for k in SCOPE if k != "benchmark_output_tokens" and not filled(scope[k])]
    require(not missing, f"请填写实验范围中的 {', '.join(missing)}")
    return scope, {row["id"]:row for row in rows}, statuses


def check(record, cards, plan=None, previous=None, full_review=False, all_questions=False):
    require(not all_questions or plan is not None, "--all-questions 需要 --plan 预登记")
    scope, rows, statuses = read_run(record, cards)
    if plan is not None:
        initial, expected, states = read_run(plan, cards)
        require(initial == scope and expected.keys() == rows.keys(), "范围或选题偏离预登记")
        for k in rows:
            require(states[k] == "pending" and filled(expected[k]["criterion"])
                    and rows[k]["criterion"] == expected[k]["criterion"], f"{k} 判据偏离预登记或预登记无效")
        print("已核对预登记范围、选题及逐题判据")
    unresolved = [k for k,v in statuses.items() if v not in ("pass", "skipped")]
    if previous is not None:
        old_scope, before, prior = read_run(previous, cards)
        require(all(scope[k] == old_scope[k] for k in scope if k != "revision"),
                "两轮范围不同，请分开评估")
        for k in rows.keys() & before.keys():
            if before[k]["criterion"]:
                require(rows[k]["criterion"] == before[k]["criterion"], f"{k} 复测判据不同")
        pending = [k for k,v in prior.items() if v not in ("pass","skipped")]
        carried = [k for k in pending if k not in rows or statuses[k] == "skipped"]
        print("上轮未解决且本轮未复测或跳过", len(carried), *carried)
        print("上轮未解决且本轮通过", *(k for k in pending if statuses.get(k)=="pass"))
        print("上轮其他未选项不会自动标记为本轮通过。")
        unresolved.extend(carried)
    counts = Counter(statuses.values())
    print(f"本次选题 {len(rows)}/{len(cards)}", *(f"{v} {counts[k]}" for k, v in STATUS.items()))
    required = [k for k, card in cards.items() if card["required"]]
    omitted = [k for k in required if k not in rows]
    skipped = [k for k in required if k in rows and rows[k]["status"] == "skipped"]
    answered = sum(statuses.get(k) in ("pass", "fail") for k in required)
    print(f"必答覆盖 {len(required) - len(omitted)}/{len(required)}，已有通过或失败判定 {answered}/{len(required)}")
    documented = sum(k in rows and statuses[k] not in ("skipped","pending")
                     and bool(rows[k]["observation"] and rows[k]["evidence"])
                     and all(evidence_exists(f,record) for f in rows[k]["evidence"]) for k in required)
    print(f"必答含观测及材料 {documented}/{len(required)}，含仍待补证的部分结论")
    print(f"必答遗漏 {len(omitted)}", *omitted)
    print(f"必答跳过 {len(skipped)}", *skipped)
    all_p0 = [k for k, card in cards.items() if card["priority"] == "P0"]
    missing_p0 = [k for k in all_p0 if k not in rows]
    covered = len(all_p0) - len(missing_p0)
    print(f"本轮选中 P0 {covered}/{len(all_p0)}，未选项未评估" if covered else "本轮未选 P0，不能推断 P0 通过")
    if all_questions:
        missing = [k for k in cards if k not in rows]
        incomplete = []
        for k,r in rows.items():
            verdict = statuses[k]
            if (verdict == "pending" or not r["observation"] or not r["evidence"]
                    or not all(evidence_exists(f, record) for f in r["evidence"])
                    or (verdict != "pass" and not (r["reason"] and r["reopen_when"]))):
                incomplete.append(k)
        unresolved.extend(missing + incomplete)
        print(f"全库遗漏 {len(missing)}", *missing)
        print(f"评审材料待补 {len(incomplete)}", *incomplete)
        print(f"已登记且材料齐备 {len(rows)-len(incomplete)}/{len(cards)}。含受阻与失败，不等于通过。")
    if full_review or all_questions:
        open_ids = set(unresolved + omitted + skipped + missing_p0)
        unresolved = [k for k in cards if k in open_ids]
        print(f"整轮复核未解决 {len(unresolved)}，P0 遗漏 {len(missing_p0)}")
        other = [k for k in unresolved if cards[k]["priority"] != "P0"]
        if other:
            print(f"其他未解决 {len(other)}", *other)
    p0 = [k for k in unresolved if cards[k]["priority"] == "P0"]
    print(f"P0 未解决 {len(p0)}", *p0)
    print("统计仅供复核，不能据此判定生产验收通过。")
    return int(bool(unresolved))


class Parser(argparse.ArgumentParser):
    def format_help(self):
        return f"{__doc__}\n{GUIDE}\n"

    def error(self, message):
        raise ValueError(f"命令参数有误，请检查命令、筛选项和路径。\n{__doc__}")


def main(argv=None):
    parser = Parser(allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("list", "ask", "init"):
        sub = commands.add_parser(command, allow_abbrev=False)
        sub.add_argument("--ids", action="append")
        sub.add_argument("--group", choices=GROUPS)
        sub.add_argument("--priority", choices=PRIORITIES)
        sub.add_argument("--required", action="store_true")
        if command == "init":
            sub.add_argument("--out", type=Path, required=True)
    paired = commands.add_parser("itl", allow_abbrev=False)
    paired.add_argument("data", type=Path)
    audit = commands.add_parser("check", allow_abbrev=False)
    audit.add_argument("record", type=Path)
    audit.add_argument("--plan", type=Path)
    audit.add_argument("--previous", type=Path)
    mode = audit.add_mutually_exclusive_group()
    mode.add_argument("--full-review", action="store_true")
    mode.add_argument("--all-questions", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.command == "itl":
            from itl import analyze
            report = analyze(read_json(args.data))
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return int(bool(report["review"]))
        cards = load_cards()
        if args.command == "check":
            return check(args.record.resolve(strict=True), cards, args.plan, args.previous, args.full_review, args.all_questions)
        ids = select(cards, args)
        if args.command == "init":
            run = {"scope": SCOPE, "ids": ids, "results": [{"id": k, **ROW} for k in ids]}
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("x", encoding="utf-8") as stream:
                json.dump(run, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            print(f"已新建 {args.out}，共 {len(ids)} 题。")
            print(GUIDE)
        elif args.command == "list":
            for key in ids:
                card = cards[key]
                print(key, card["priority"], card["category"], card["title"], sep="\t")
        else:
            print("# 昇腾推理服务场景评测\n")
            print("逐题给出判据、实测结果和可复核证据。缺少证据时说明阻碍及所需材料。"
                  "非必答题若不适用，列出依据和重新评测的触发条件。\n")
            for key in ids:
                card = cards[key]
                print(f"## {key} {card['title']}\n")
                if card["required"]:
                    print("每轮必答。即使不实施该方案，也请说明取舍并给出证据。证据不足时标记受阻。\n")
                print(f"适用情形　{card['when']}\n\n{card['question']}\n")
        return 0
    except json.JSONDecodeError as exc:
        print(f"JSON 格式有误，第 {exc.lineno} 行第 {exc.colno} 列", file=sys.stderr)
    except UnicodeError:
        print("请使用 UTF-8 编码的 JSON 文件", file=sys.stderr)
    except FileExistsError as exc:
        print(f"路径已存在，未覆盖 {exc.filename}", file=sys.stderr)
    except OSError as exc:
        print(f"文件读写失败 {exc.filename}，错误码 {exc.errno}", file=sys.stderr)
    except (ValueError, RuntimeError) as exc:
        print(f"错误　{exc}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
