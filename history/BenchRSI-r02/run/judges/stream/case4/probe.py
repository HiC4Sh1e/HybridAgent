"""在当前目录运行 py -3.10 -B probe.py。使用小规模逐位置和逐毫秒枚举作对照。"""
from engine import Call, Trace, report


def rank(values, p):
    if not values:
        return None
    return sorted(values)[(len(values) * p - 1) // 100]


def reference(calls, traces, clocks, window, limits):
    left, right = window
    busy = set()
    generated = 0
    arrivals = {c.key: [None] * c.size for c in calls}
    for t in traces:
        start, end = t.begin + clocks[t.worker], t.end + clocks[t.worker]
        busy.update((t.worker, ms) for ms in range(start, end) if left <= ms < right)
        if left <= end < right:
            generated += t.count
        if t.received is None:
            continue
        times = arrivals[t.key]
        for pos in range(t.base + t.offset, t.base + t.offset + t.count):
            if times[pos] is None or t.received < times[pos]:
                times[pos] = t.received

    samples = {}
    durations = []
    qualified = good = 0
    for c in calls:
        if not left <= c.issued < right:
            continue
        times = arrivals[c.key]
        samples[c.key] = None
        if c.status != 'ok' or None in times:
            continue
        shown = [max(times[:i + 1]) for i in range(c.size)]
        gaps = [b - a for a, b in zip(shown, shown[1:])]
        sample = (shown[0] - c.issued, rank(gaps, 99), shown[-1] - c.issued)
        samples[c.key] = sample
        durations.append(sample[2])
        if all(x <= cap for x, cap in zip(sample, limits)):
            qualified += 1
            good += c.size
    seconds = (right - left) / 1000
    return dict(samples=samples, submitted=len(samples), finished=len(durations),
                qualified=qualified, pass_rate=qualified / len(samples) if samples else None,
                p95_ms=rank(durations, 95), good_tps=good / seconds,
                worker_ms=len(busy), generated_tps=generated / seconds)


def check(name, calls, traces, *, clocks=None, window=(0, 10), limits=(12, 0, 12)):
    clocks = clocks or {'w': 0}
    expected = reference(calls, traces, clocks, window, limits)
    actual = report(calls, traces, clocks, window, limits)
    reverse = report(calls[::-1], traces[::-1], clocks, window, limits)
    assert reverse == actual, name
    print(name)
    diff = [k for k in expected if expected[k] != actual[k]]
    if diff:
        for k in diff:
            print(f'  {k} 应为 {expected[k]}，实为 {actual[k]}')
    else:
        print('  全部相符', actual)
    return expected, actual


def batch(key, number, start, end, worker='w'):
    return Trace(key, 0, 0, worker, number, start, end, 0, 2, end)


if __name__ == '__main__':
    a = [Call('a', 0, 'ok', 5)]
    packets = [
        Trace('a', 0, 0, 'w', 1, 1, 2, 0, 2, 12),
        Trace('a', 0, 0, 'w', 2, 3, 4, 2, 3, 6),
        Trace('a', 1, 0, 'w', 3, 5, 6, 0, 2, None),
        Trace('a', 1, 0, 'w', 4, 7, 8, 2, 1, 9),
    ]
    check('A 缓存中的长块被同起点短块覆盖', a, packets)
    check('对照 删除短块', a, packets[:-1])
    calls = [Call(k, 0, 'ok', 2) for k in 'abc']
    first = batch('a', 1, 1, 4)
    check('B1 同一工作节点两个批次同时开始', calls[:2],
          [first, batch('b', 2, 1, 7)])
    check('B2 同一工作节点两个批次同时结束', calls,
          [first, batch('b', 2, 2, 4), batch('c', 3, 6, 7)])
    check('对照 同批两行与跨节点并行', calls,
          [first, batch('b', 1, 1, 4), batch('c', 1, 1, 4, 'v')],
          clocks={'w': 0, 'v': 0})
    check('对照 时钟换算、窗口两端、排空、收包缺失、非成功状态及分位数',
          [Call('old', 0, 'cancel', 2), Call('x', 10, 'ok', 101),
           Call('y', 11, 'ok', 2), Call('z', 12, 'error', 2), Call('r', 20, 'ok', 2)],
          [Trace('old', 0, 0, 'w', 1, 3, 5, 0, 2, None),
           Trace('x', 0, 0, 'w', 2, 6, 8, 0, 100, 14),
           Trace('x', 0, 0, 'w', 3, 13, 15, 100, 1, 25),
           Trace('y', 0, 0, 'w', 4, 9, 10, 0, 2, None),
           Trace('z', 0, 0, 'w', 5, 11, 12, 0, 2, 19)],
          clocks={'w': 5}, window=(10, 20), limits=(4, 0, 15))
    check('对照 无提交且存在窗外请求的计算', [Call('a', 0, 'ok', 2)],
          [first], window=(2, 5))