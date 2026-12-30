"""Exact directional power of BenchRSI's two-sided paired sign test.

Run py -3.10 power.py to write development/power.json, or add --check
to verify the saved report. Inputs are synthetic probabilities in tenths.
"""

import argparse
import json
from fractions import Fraction
from functools import cache
from itertools import count
from math import comb
from pathlib import Path


OUTPUT = Path(__file__).resolve().parent / "development" / "power.json"
SIZES = (8, 12, 16, 24, 32, 48, 64)
SCENARIOS = ((4, 5, 1), (6, 3, 1))
ALPHA = Fraction(1, 20)
TARGET = Fraction(4, 5)


@cache
def positive_weight(m, win, loss):
    """Weight of significant positive outcomes among m non-tied families."""
    tail = weight = 0
    for losses in range((m + 1) // 2):  # strictly fewer losses than wins
        ways = comb(m, losses)
        tail += ways
        # Exact two-sided p = 2 * tail / 2**m on this side of zero.
        if 2 * tail * ALPHA.denominator > ALPHA.numerator * 2**m:
            break
        weight += ways * win ** (m - losses) * loss**losses
    return weight


def power(n, win, tie, loss):
    """Marginalize over all tie counts, keeping integer weights until division."""
    if min(win, tie, loss) < 0 or win + tie + loss != 10:
        raise ValueError("win, tie and loss must be nonnegative and sum to 10")
    weight = sum(
        comb(n, m) * tie ** (n - m) * positive_weight(m, win, loss)
        for m in range(n + 1)
    )
    return Fraction(weight, 10**n)


def scenario(rates):
    # A discrete test can have nonmonotone power, so scan every integer n.
    first = next(n for n in count(1) if power(n, *rates) >= TARGET)
    return {
        "rates": dict(zip(("win", "tie", "loss"), (v / 10 for v in rates))),
        "power_by_families": {str(n): float(power(n, *rates)) for n in SIZES},
        "first_n_at_target": first,
        "power_at_previous_n": float(power(first - 1, *rates)),
        "power_at_first_n": float(power(first, *rates)),
    }


def report():
    return {
        "assumptions": "合成假设。场景族独立同分布，每族只计一次胜、平或负，族内重复不增加族数。",
        "event": "胜数大于负数，且去平后配对双侧精确符号检验 p ≤ α。全平不通过。",
        "scope": "仅计算该检验的正向显著概率，不等于通过全部发布门槛的概率。",
        "method": "按三项分布枚举胜平负，精确比较分数，输出概率转为浮点数。逐个检查正整数族数，取首次达标值。",
        "alpha": float(ALPHA),
        "target": float(TARGET),
        "scenarios": [scenario(rates) for rates in SCENARIOS],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = report()
    if args.check:
        if json.loads(OUTPUT.read_text(encoding="utf-8")) != result:
            raise SystemExit("power.json differs from the exact calculation")
        print("power.json OK")
    else:
        OUTPUT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")
