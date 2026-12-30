"""在票据目录中执行 py -3.10 -B probe.py。只使用小归档和公开 report 接口。"""
from math import ceil
from statistics import mean
from engine import Call, Trace, report

WINDOW = (0, 1000)
LIMITS = (40, 0, 40)
W = {"w": 0}


def percentile(values, p):
    return sorted(values)[ceil(len(values) * p / 100) - 1] if values else None


def reference(calls, traces, clocks, window, limits):
    # 客户端逐位置记最早收包时间，服务端逐毫秒标忙。独立于被测实现的分组算法。
    left, right = window
    arrivals = {c.key: [None] * c.size for c in calls}
    busy, generated = set(), 0
    for t in traces:
        begin, end = t.begin + clocks[t.worker], t.end + clocks[t.worker]
        busy.update((t.worker, ms) for ms in range(max(left, begin), min(right, end)))
        if left <= end < right:
            generated += t.count
        if t.received is not None:
            a = arrivals[t.key]
            lo = t.base + t.offset
            for i in range(lo, lo + t.count):
                a[i] = t.received if a[i] is None else min(t.received, a[i])

    samples, latencies, details = {}, [], {}
    qualified = useful = 0
    for c in calls:
        if not left <= c.issued < right:
            continue
        samples[c.key] = None
        a = arrivals[c.key]
        if c.status != "ok" or None in a:
            continue
        display = [a[0]]
        for value in a[1:]:
            display.append(max(display[-1], value))
        gaps = [v - u for u, v in zip(display, display[1:])]
        sample = (display[0] - c.issued, percentile(gaps, 99), display[-1] - c.issued)
        details[c.key] = (mean(gaps), percentile(gaps, 50), percentile(gaps, 90),
                          percentile(gaps, 99), min(gaps), max(gaps))
        samples[c.key] = sample
        latencies.append(sample[2])
        if all(x <= cap for x, cap in zip(sample, limits)):
            qualified += 1
            useful += c.size
    seconds = (right - left) / 1000
    return dict(samples=samples, submitted=len(samples), finished=len(latencies),
                qualified=qualified, pass_rate=qualified / len(samples) if samples else None,
                p95_ms=percentile(latencies, 95), good_tps=useful / seconds,
                worker_ms=len(busy), generated_tps=generated / seconds), details


def run(name, calls, traces, window=WINDOW, limits=LIMITS, clocks=W):
    args = (calls, traces, clocks, window, limits)
    expected, details = reference(*args)
    observed = report(*args)
    assert observed == report(calls[::-1], traces[::-1], clocks, window, limits)
    print(name, "期望", expected)
    print("实际", observed)
    if details:
        print("参考展示间隔毫秒（均值、P50、P90、P99、最小、最大）", details)
    diff = {k: (v, observed[k]) for k, v in expected.items() if v != observed[k]}
    print("差异（期望、实际）", diff)
    return diff


def retry(receipt, recovery=None):
    rows = [Trace("r", 0, 0, "w", 1, 1, 5, 0, 1, 40),
            Trace("r", 0, 0, "w", 2, 6, 10, 1, 3, 20),
            Trace("r", 1, 1, "w", 3, 11, 15, 0, 1, receipt)]
    if recovery:
        rows.append(Trace("r", 1, 1, "w", 4, 16, 19, 1, 2, recovery))
    return run(f"C1 短块收包={receipt} 补包={recovery}", [Call("r", 0, "ok", 4)], rows)


def workers(intervals, window=WINDOW):
    calls = [Call(str(i), 0, "error", 2) for i in range(len(intervals))]
    rows = [Trace(str(i), 0, 0, "w", i, begin, end, 0, 2, None)
            for i, (begin, end) in enumerate(intervals)]
    return run(f"C2 批次={intervals} 窗={window}", calls, rows, window)


def main():
    calls = [Call("a", 0, "ok", 4), Call("b", 0, "cancel", 4)]
    rows = [Trace(c.key, 0, 0, "w", 1, 1, 10, 0, 4, 12) for c in calls]
    assert not run("同批成功和取消", calls, rows, limits=(12, 0, 12))
    assert not run("空归档", [], [])
    assert not retry(50)
    assert retry(30)["samples"] == ({"r": (40, 0, 40)}, {"r": None})
    assert retry(20)["finished"] == (1, 0)
    assert retry(30, 90)["samples"] == ({"r": (40, 0, 40)}, {"r": (40, 50, 90)})
    assert not workers([(10, 30), (11, 20)])
    assert workers([(10, 30), (10, 20)]) == {"worker_ms": (20, 10)}
    assert workers([(10, 30), (20, 30), (50, 60)]) == {"worker_ms": (30, 50)}
    assert workers([(5, 30), (8, 20)], (10, 1010)) == {"worker_ms": (20, 10)}
    calls = [Call("old", 0, "error", 2), Call("in", 10, "ok", 2),
             Call("out", 30, "cancel", 2), Call("lost", 15, "ok", 2)]
    rows = [Trace("old", 0, 0, "w", 1, 2, 5, 0, 2, None),
            Trace("in", 0, 0, "w", 2, 10, 25, 0, 2, 40),
            Trace("out", 0, 0, "x", 1, 40, 45, 0, 2, None),
            Trace("lost", 0, 0, "x", 2, 24, 29, 0, 2, None)]
    assert not run("时钟校正、左右边界、跨窗排空及缺包", calls, rows, (10, 30),
                   (30, 0, 30), {"w": 5, "x": -5})
    for size in (100, 101, 1024):
        rows = [Trace("p", 0, 0, "w", 1, 1, 5, 0, 1, 10),
                Trace("p", 0, 0, "w", 2, 6, 9, 1, size - 1, 30)]
        assert not run(f"P99 目标长度={size}", [Call("p", 0, "ok", size)], rows)
    print("全部对照及差异断言通过")


if __name__ == "__main__":
    main()

