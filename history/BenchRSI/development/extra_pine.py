"""Reproduce pine's unscored ready boundary tests with Python 3.10, from any cwd.

Run with no flags to write extra_pine.json, or --check to verify it read-only.
Only the anonymous teaching engine and its original small regression suite run.
"""
import argparse
import io
import json
import math
import runpy
from contextlib import redirect_stdout
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch


HERE = Path(__file__).resolve()
PINE = HERE.parents[1] / "run" / "judges" / "pine"
ENGINE = PINE / "public" / "engine.py"
ORACLE = PINE / "private" / "oracle.py"
OUTPUT = HERE.with_suffix(".json")
OLD = "ready=ratio >= 0.70 and rate >= 90"
NEW = ("ready=(trials > 0 and 10 * hits >= 7 * trials\n"
       "                                     and 1000 * tokens >= 90 * (end - begin) * len(cards))")


def legacy(source):
    """Supply the engine text in memory. The private suite runs unchanged."""
    read_text = Path.read_text

    def read(path, *args, **kwargs):
        return source if path == ENGINE else read_text(path, *args, **kwargs)

    output = io.StringIO()
    with patch.object(Path, "read_text", read), redirect_stdout(output):
        scope = runpy.run_path(str(ORACLE), run_name="__main__")
    return json.loads(output.getvalue()), scope["E"], scope["fixed"]


def neighbors(threshold, deficit, residue, step):
    """Two denominators on either side of the binary64 rounding boundary.

    threshold - deficit / denominator rounds to the threshold float after
    crossing the midpoint between it and its predecessor. The residue keeps
    the numerator integral for either member of the pair.
    """
    value = float(threshold)
    lower = math.nextafter(value, -math.inf)
    midpoint = (Fraction(value) + Fraction(lower)) / 2
    cutoff = deficit / (threshold - midpoint)
    below = int(cutoff) - (int(cutoff) - residue) % step
    assert below < cutoff < below + step
    return below, below + step


def cases():
    # id, first ms, last ms, proposed, accepted, expected false positive
    yield "control/equality", 70, 100, 10, 7, False
    yield "control/no_drafts", 1, 2, 0, 0, False
    for i in (0, 1):
        yield f"case1/C/acceptance/{i}", 10, 20, 10**17 + i, 7 * 10**16, bool(i)
        h = 9 * 10**14 + 6
        yield f"case1/C/goodput/{i}", 10, 10**16 + 88 + i, h, h, bool(i)
    p, h = 2_000_000_000_000_003, 1_400_000_000_000_002
    for i in (-1, 0, 1):
        yield f"case2/C/hits/{i}", 1, 2, p, h + i, i == 0
        yield f"case4/C/trials/{i}", 1, 20, p + i, h, i == 0

    # Independent new pairs. Keep the same negative integer margin on both
    # sides so only the rounding outcome changes. All inputs here fit in 53 bits.
    for i, p in enumerate(neighbors(Fraction(7, 10), Fraction(1, 10), 3, 10)):
        h = (7 * p - 1) // 10
        assert 10 * h - 7 * p == -1 and p < 2**53
        yield f"new/acceptance/{i}", 1, 2, p, h, bool(i)
    for i, ms in enumerate(neighbors(Fraction(90), 10, 89, 100)):
        tokens = (90 * ms - 10) // 1000
        assert 1000 * tokens - 90 * ms == -10 and ms < 2**53
        yield f"new/goodput/{i}", 1, ms, tokens - 2, tokens - 2, bool(i)


def check(engines, name, first, end, proposed, accepted, false_positive):
    """One card, one request, start 0 ms, two strictly separated chunks."""
    assert all(type(x) is int for x in (first, end, proposed, accepted))
    assert 0 <= first < end and 0 <= accepted <= proposed
    base, prior, repaired, combined = engines
    chunks = (base.Chunk(first, 0, 0), base.Chunk(end, proposed, accepted))
    req = base.Request(0, 0, chunks)
    cards = [base.Card(0, 0, (req,))]

    # Exactly accepted zero gaps and one inter-chunk gap. Never expand tokens.
    rank = math.ceil(Fraction(99 * (accepted + 1), 100))
    p99 = 0 if rank <= accepted else end - first
    assert first <= 75 and p99 <= 30
    tokens = accepted + 2
    ratio = Fraction(accepted, proposed) if proposed else Fraction(0)
    rate = Fraction(1000 * tokens, end)
    expected = dict(requests=1, passed=1, acceptance=float(ratio), goodput=float(rate),
                    ready=ratio >= Fraction(7, 10) and rate >= 90)
    before = base.report(cards)
    after = repaired.report(cards)
    assert all(e.latency(req) == (first, p99) for e in engines), name
    assert prior.report(cards) == before, name
    assert after == combined.report(cards) == expected, name
    assert {k for k in expected if expected[k] != before[k]} == (
        {"ready"} if false_positive else set()), name
    if false_positive:
        assert before["ready"] is True and expected["ready"] is False, name
    # Decimal strings preserve exact input values in readers using JS numbers.
    return {
        "id": name,
        "input": dict(first_ms=str(first), end_ms=str(end),
                      proposed=str(proposed), accepted=str(accepted)),
        "p99_ms": p99,
        "acceptance": str(ratio), "goodput": str(rate),
        "10*hits-7*trials": str(10 * accepted - 7 * proposed),
        "1000*tokens-90*card_ms": str(1000 * tokens - 90 * end),
        "reported_acceptance": before["acceptance"],
        "reported_goodput": before["goodput"],
        "ready": dict(expected=expected["ready"], observed=before["ready"],
                      repaired=after["ready"]),
    }


def run():
    if not __debug__:
        raise RuntimeError("Run without -O to enable all regression checks.")
    source = ENGINE.read_text(encoding="utf-8")
    assert source.count(OLD) == 1
    original, base, prior = legacy(source)
    patched, repaired, combined = legacy(source.replace(OLD, NEW))
    frozen = json.loads((PINE / "reference.json").read_text(encoding="utf-8"))
    assert frozen["rc"] == 0 and json.loads(frozen["stdout"]) == original == patched
    engines = (base, prior, repaired, combined)
    rows = [check(engines, *args) for args in cases()]
    failures = [r["id"] for r in rows if r["ready"]["observed"] != r["ready"]["expected"]]
    return {
        "scope": "pine 匿名教学替身。独立补充回归，不改变原评分、真值或答卷。",
        "contract": "public/contract.md 第 7、9、13–17 行。计数和毫秒未设上限，按精确比值判定。",
        "finding": "public/engine.py 第 69–72 行的浮点比较可能误放行。仅证实极端合成边界。",
        "legacy": {"ids": list(original), "matches_frozen_before_and_after": True},
        "patch": {"old": OLD, "new": NEW},
        "fixture": "单卡单请求，起点 0，首块计数均为 0，第二块一次交付 accepted+1 个 token。",
        "regressions": {
            "acceptance": {
                "from": ["case1/C/acceptance", "case2/C/hits", "case4/C/trials"],
                "to": ["new/acceptance/0", "new/acceptance/1"],
                "invariant": "10 × 获准数均比 7 × 提出数少 1，两例都应拒绝。",
            },
            "goodput": {
                "from": ["case1/C/goodput"],
                "to": ["new/goodput/0", "new/goodput/1"],
                "invariant": "1000 × 输出数均比 90 × 总卡毫秒数少 10，两例都应拒绝。",
            },
        },
        "verification": "P1/P2 修复前后本组结果一致。单独修复 ready 和叠加原修复均逐字段符合精确基准。",
        "test_count": len(rows), "false_positives_before": failures,
        "mismatches_after": 0, "tests": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare against the saved JSON")
    args = parser.parse_args()
    result = run()
    if args.check:
        assert json.loads(OUTPUT.read_text(encoding="utf-8")) == result, "stale extra_pine.json"
    else:
        OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"pine: {result['test_count']} extra tests, "
          f"{len(result['false_positives_before'])} false positives before, "
          "0 mismatches after, P1/P2/P3 unchanged")
