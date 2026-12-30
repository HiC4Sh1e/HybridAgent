"""Paired comparisons use fractions. Calibration errors use percentages."""

from collections.abc import Mapping
from math import isfinite
from numbers import Real
from random import Random
from statistics import mean, median


_DRAWS = 3000


def _number(value, name, *, allow_zero=False):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} is out of range") from exc
    if not isfinite(result) or result < 0 or (result == 0 and not allow_zero):
        domain = "nonnegative" if allow_zero else "positive"
        raise ValueError(f"{name} must be finite and {domain}")
    return result


def _interval(draws):
    ordered = sorted(draws)
    return [ordered[74], ordered[2924]]


def _median(values):
    result = median(values)
    if isfinite(result):
        return result
    # The sum of the two central values can overflow for even sample sizes.
    return median(v / 2 for v in values) * 2


def _advantage(x, y):
    total = x + y
    if not isfinite(total):
        return (y - x) / (x / 2 + y / 2)
    return 2 * ((y - x) / total)


def paired(xs, ys, *, seed=9102, noise=0.0, margin=0.05):
    """Compare column medians, resampling entire pairs. Lower is better."""
    noise = _number(noise, "noise", allow_zero=True)
    margin = _number(margin, "margin", allow_zero=True)
    xs = tuple(_number(v, "xs") for v in xs)
    ys = tuple(_number(v, "ys") for v in ys)
    n = len(xs)
    if n != len(ys) or n < 3:
        raise ValueError("expected equal lengths with at least three pairs")

    x, y = _median(xs), _median(ys)
    pairs = list(zip(xs, ys))
    rng = Random(seed)

    def draw():
        a, b = zip(*rng.choices(pairs, k=n))
        return _advantage(_median(a), _median(b))

    lo, hi = _interval(draw() for _ in range(_DRAWS))
    threshold = max(noise, margin)
    if lo > threshold:
        label = "X"
    elif hi < -threshold:
        label = "Y"
    elif -margin <= lo and hi <= margin:
        label = "tie"
    else:
        label = "uncertain"
    return dict(x=x, y=y, delta=_advantage(x, y), ci=[lo, hi], label=label)


def summarize(rows):
    """Bootstrap whole tasks. Omitting the sole task gives an undefined MdAPE."""
    grouped = {}
    for i, row in enumerate(rows):
        if not isinstance(row, Mapping) or not {"task", "estimate", "actual"} <= row.keys():
            raise ValueError(f"row {i} needs task, estimate and actual")
        task = row["task"]
        if type(task) is not int or not 1 <= task <= 5:
            raise ValueError(f"row {i} task must be an integer from 1 to 5")
        estimate = _number(row["estimate"], f"row {i} estimate")
        actual = _number(row["actual"], f"row {i} actual")
        error = abs(estimate - actual) / actual * 100
        if not isfinite(error):
            raise ValueError(f"row {i} percentage error is out of range")
        grouped.setdefault(task, []).append(error)
    if not grouped:
        raise ValueError("expected at least one calibration row")

    tasks = sorted(grouped)
    errors = [e for t in tasks for e in grouped[t]]
    leave_one = {}
    for omitted in tasks:
        remaining = [e for t in tasks if t != omitted for e in grouped[t]]
        leave_one[str(omitted)] = _median(remaining) if remaining else None

    rng = Random(9102)

    def draw():
        sample = rng.choices(tasks, k=len(tasks))
        return _median([e for t in sample for e in grouped[t]])

    return dict(
        n=len(errors), tasks=len(tasks), mdape=_median(errors), mape=mean(errors),
        task_mae=mean(mean(grouped[t]) for t in tasks), leave_one=leave_one,
        ci=_interval(draw() for _ in range(_DRAWS)),
    )


if __name__ == "__main__":
    from unittest import TestCase

    test = TestCase()
    xs = [1, 2, 3, 4]
    ys = [2, 4, 6, 8]
    test.assertEqual(paired(xs, ys), dict(
        x=2.5, y=5, delta=2 / 3, ci=[2 / 3, 2 / 3], label="X"))
    test.assertEqual(paired(ys, xs)["label"], "Y")
    test.assertEqual(paired(xs, xs)["label"], "tie")
    test.assertEqual(paired(xs, ys, noise=2 / 3)["label"], "uncertain")
    test.assertEqual(paired([39] * 3, [41] * 3)["label"], "tie")
    mixed = paired([1, 2, 3], [5, 2, 1])
    test.assertEqual(mixed["delta"], 0)
    test.assertEqual(mixed["label"], "uncertain")
    test.assertEqual(mixed["ci"], [-1, 4 / 3])
    # The point estimate clears the threshold, but the lower endpoint does not.
    borderline = paired([1, 2, 3], [4, 3, 20], noise=0.4)
    test.assertEqual(borderline["delta"], 2 / 3)
    test.assertEqual(borderline["ci"], [0.4, 34 / 23])
    test.assertEqual(borderline["label"], "uncertain")

    rows = [dict(task=1, estimate=2, actual=2)] * 9
    test.assertEqual(summarize(rows)["leave_one"], {"1": None})
    rows.append(dict(task=5, estimate=4, actual=2))
    test.assertEqual(summarize(rows), dict(
        n=10, tasks=2, mdape=0, mape=10, task_mae=50,
        leave_one={"1": 100, "5": 0}, ci=[0, 100]))

    for invalid in (0, -1, True, None, "1", float("inf"), float("nan")):
        test.assertRaises(ValueError, paired, [invalid] * 3, [1] * 3)
        for field in ("estimate", "actual", "task"):
            test.assertRaises(ValueError, summarize, [{**rows[0], field: invalid}])
    test.assertRaises(ValueError, paired, xs, ys[:-1])
    test.assertRaises(ValueError, paired, xs[:2], ys[:2])
    test.assertRaises(ValueError, paired, xs, ys, noise=-1)
    test.assertRaises(ValueError, paired, xs, ys, margin=float("nan"))
    for invalid_rows in ([], [{}], [dict(rows[0], task=6)], [dict(rows[0], task=1.0)]):
        test.assertRaises(ValueError, summarize, invalid_rows)
    print("Calibration statistics tests passed.")
