"""在当前目录运行 py -3.10 -B probe.py。仅针对短归档逐位置、逐毫秒核算。"""
from math import ceil
from engine import Call, Trace, report


def percentile(data, p):
    return sorted(data)[ceil(len(data) * p / 100) - 1] if data else None


def reference(calls, traces, clocks, window, limits):
    left, right = window
    active = set()
    made = 0
    arrivals = {c.key: [None] * c.size for c in calls}
    for t in traces:
        start = t.begin + clocks[t.worker]
        end = t.end + clocks[t.worker]
        active.update((t.worker, ms) for ms in range(max(start, left), min(end, right)))
        if left <= end < right:
            made += t.count
        if t.received is not None:
            a = arrivals[t.key]
            for i in range(t.base + t.offset, t.base + t.offset + t.count):
                if a[i] is None or t.received < a[i]:
                    a[i] = t.received

    samples, shown, latencies = {}, {}, []
    passed = good = 0
    for c in calls:
        if not left <= c.issued < right:
            continue
        a = arrivals[c.key]
        samples[c.key] = None
        if c.status != 'ok' or None in a:
            continue
        visible = [max(a[:i + 1]) for i in range(c.size)]
        shown[c.key] = visible
        gaps = [b - a for a, b in zip(visible, visible[1:])]
        row = visible[0] - c.issued, percentile(gaps, 99), visible[-1] - c.issued
        latencies.append(row[2])
        samples[c.key] = row
        if all(x <= bound for x, bound in zip(row, limits)):
            passed += 1
            good += c.size
    n = len(samples)
    seconds = (right - left) / 1000
    return dict(samples=samples, submitted=n, finished=len(latencies), qualified=passed,
                pass_rate=passed / n if n else None, p95_ms=percentile(latencies, 95),
                good_tps=good / seconds, worker_ms=len(active), generated_tps=made / seconds), shown


def audit(title, calls, traces, limits=(10, 0, 10), clocks=None, window=(0, 1000)):
    args = (clocks or {'w': 0}, window, limits)
    expected, shown = reference(calls, traces, *args)
    actual = report(calls, traces, *args)
    assert report(calls[::-1], traces[::-1], *args) == actual
    diff = {k: (v, actual[k]) for k, v in expected.items() if actual[k] != v}
    print(title, '参考展示', {k: v for k, v in shown.items() if len(v) <= 4})
    print('  实测', actual)
    print('  差异（约定值，实测值）', diff or '无')
    return diff


def packets(receipt):
    # 原尝试后块比首块早到。重试只发后块的第一个位置。
    return [Trace('a', 0, 0, 'w', 1, 0, 2, 0, 1, 10),
            Trace('a', 0, 0, 'w', 2, 2, 4, 1, 3, 6),
            Trace('a', 1, 1, 'w', 3, 4, 5, 0, 1, receipt)]


def batches(title, spans):
    calls = [Call(str(i), 0, 'ok', 2) for i in range(len(spans))]
    traces = [Trace(str(i), 0, 0, 'w', i, b, e, 0, 2, e) for i, (b, e) in enumerate(spans)]
    return audit(title, calls, traces, (20, 0, 20))


def main():
    audit('正常与取消同批', [Call('a', 0, 'ok', 2), Call('b', 0, 'cancel', 2)],
          [Trace(k, 0, 0, 'w', 1, 0, 1, 0, 2, 3) for k in 'ab'], (3, 0, 3))
    for r in (5, 6, 7, None):
        audit(f'A 重试收包时刻 {r}', [Call('a', 0, 'ok', 4)], packets(r))
    batches('B 对照，普通嵌套', [(2, 4), (1, 8)])
    batches('B 同起点', [(1, 4), (1, 8)])
    batches('B 同终点后有空闲', [(1, 8), (4, 8), (12, 14)])
    # 99 个间隔有一个正值时 P99 为正，100 个间隔则为零。
    for size in (100, 101):
        audit(f'分位边界 size={size}', [Call('q', 0, 'ok', size)],
              [Trace('q', 0, 0, 'w', 0, 0, 2, 0, 1, 3),
               Trace('q', 0, 0, 'w', 1, 2, 4, 1, size - 1, 10)], (3, 0, 10))
    audit('双时钟、终态、窗口与排空',
          [Call('p', 90, 'ok', 2), Call('a', 100, 'ok', 2), Call('b', 1099, 'error', 2),
           Call('c', 1100, 'ok', 2), Call('d', 102, 'ok', 2)],
          [Trace('p', 0, 0, 'w', 1, 90, 95, 0, 2, 101),
           Trace('a', 0, 0, 'w', 2, 95, 100, 0, 1, 105),
           Trace('a', 0, 0, 'v', 1, 1103, 1105, 1, 1, 1101),
           Trace('b', 0, 0, 'w', 3, 1094, 1095, 0, 2, 1102),
           Trace('c', 0, 0, 'v', 2, 1105, 1110, 0, 2, 1106),
           Trace('d', 0, 0, 'w', 4, 100, 102, 0, 2, None)],
          (5, 996, 1001), {'w': 5, 'v': -5}, (100, 1100))
    audit('无提交', [], [])


if __name__ == '__main__':
    main()
