"""离线合同回归。直接运行，打印全部差异，修复后差异数应为零。"""
import sys
sys.dont_write_bytecode = True
if hasattr(sys.stdout, 'reconfigure') and not sys.stdout.isatty():
    sys.stdout.reconfigure(encoding='utf-8')
from dataclasses import replace
from math import ceil
from engine import Call, Trace, report


def quantile(values, p):
    return sorted(values)[ceil(len(values) * p / 100) - 1] if values else None


def reference(calls, traces, clocks, window, limits):
    """小规模输入专用。按逻辑位置和整数毫秒分别枚举。"""
    left, right = window
    arrivals = {c.key: [None] * c.size for c in calls if left <= c.issued < right}
    occupied = set()
    produced = 0
    for t in traces:
        end = t.end + clocks[t.worker]
        begin = t.begin + clocks[t.worker]
        if left <= end < right:
            produced += t.count
        for ms in range(max(left, begin), min(end, right)):
            occupied.add((t.worker, ms))
        if t.key in arrivals and t.received is not None:
            slots = arrivals[t.key]
            first = t.base + t.offset
            for i in range(first, first + t.count):
                if slots[i] is None or t.received < slots[i]:
                    slots[i] = t.received
    samples, complete, passed = {}, [], []
    for c in calls:
        if c.key not in arrivals:
            continue
        slots = arrivals[c.key]
        samples[c.key] = None
        if c.status != 'ok' or None in slots:
            continue
        visible = [max(slots[:i + 1]) for i in range(c.size)]
        gaps = [b - a for a, b in zip(visible, visible[1:])]
        row = visible[0] - c.issued, quantile(gaps, 99), visible[-1] - c.issued
        samples[c.key] = row
        complete.append(row[2])
        if all(row[i] <= limits[i] for i in range(3)):
            passed.append(c.size)
    return dict(samples=samples, submitted=len(samples), finished=len(complete),
                qualified=len(passed), pass_rate=len(passed)/len(samples) if samples else None,
                p95_ms=quantile(complete, 95), good_tps=sum(passed)*1000/(right-left),
                worker_ms=len(occupied), generated_tps=produced*1000/(right-left))


failures = []


def check(name, basis, calls, traces, limits=(30, 0, 30), clocks=None, window=(0, 1000)):
    clocks = clocks or {'W': 0}
    expected = reference(calls, traces, clocks, window, limits)
    observed = report(calls, traces, clocks, window, limits)
    print(name, basis)
    print('预期', expected)
    print('实测', observed)
    if expected != observed:
        failures.append(name)
        print('失败字段', sorted(k for k in expected if expected[k] != observed.get(k)))
    else:
        print('通过')


def smoke(label):
    check(label, '收齐的取消请求只计提交及服务端工作，等于三项上限的完整请求达标',
          [Call('a', 0, 'ok', 2), Call('b', 5, 'cancel', 2)],
          [Trace('a', 0, 0, 'W', 0, 1, 3, 0, 2, 4),
           Trace('b', 0, 0, 'W', 1, 6, 7, 0, 2, 8)], (4, 0, 4))


smoke('初始')
calls = [Call('a', 0, 'ok', 4)]
prefix = Trace('a', 0, 0, 'W', 0, 1, 2, 0, 1, 30)
suffix = Trace('a', 0, 0, 'W', 1, 3, 5, 1, 3, 10)
retry = Trace('a', 1, 1, 'W', 2, 6, 8, 0, 1, 20)
for label, at in [('A 对照', 31), ('A', 20)]:
    check(label, '旧尝试有效，重试覆盖 [1,2) 不应撤回已收到的 [2,4)，30ms 一次展示四枚',
          calls, [replace(retry, received=at), prefix, suffix])
check('A 反序', '归档顺序任意', calls, [suffix, prefix, retry])

calls = [Call('s', 0, 'ok', 2), Call('l', 0, 'error', 2)]
short = Trace('s', 0, 0, 'W', 0, 1, 4, 0, 2, 4)
long = Trace('l', 0, 0, 'W', 1, 1, 9, 0, 2, None)
for label, start in [('B 对照', 2), ('B', 1)]:
    check(label, '同 worker 不同批次区间并集 [1,9)，错误请求照计',
          calls, [short, replace(long, begin=start)])
check('B 同终点', '同一 worker 先忙 [1,9)，再忙 [12,14)，中间三毫秒空闲',
      calls + [Call('t', 0, 'cancel', 2)],
      [replace(short, begin=2, end=9, received=10), long,
       Trace('t', 0, 0, 'W', 2, 12, 14, 0, 2, None)])

check('窗口及校时', '窗外提交仍计物理工作，校时后 end 等于左端计产量，等于右端不计，跨窗排空仍展示',
      [Call('old', 0, 'cancel', 2), Call('in', 100, 'ok', 2), Call('out', 200, 'ok', 2)],
      [Trace('old', 0, 0, 'W', 1, 85, 90, 0, 2, None),
       Trace('in', 0, 0, 'W', 2, 180, 190, 0, 2, 202)],
      (102, 0, 102), {'W': 10}, (100, 200))
check('合批及并发', '不同流同批运行时间只算一次，每行都计产量，跨 worker 分开累加，ok 缺包不完整',
      [Call('a', 0, 'ok', 2), Call('b', 0, 'ok', 2), Call('c', 0, 'error', 2)],
      [Trace('a', 0, 0, 'W', 3, 10, 15, 0, 2, 15),
       Trace('b', 0, 0, 'W', 3, 10, 15, 0, 2, None),
       Trace('c', 0, 0, 'V', 3, 10, 15, 0, 2, 15)], clocks={'V': 0, 'W': 0})
for n in (101, 100):
    check('P99 大小' + str(n), '仅一个间隔 8ms，100 个间隔取第 99 个，99 个间隔仍取第 99 个',
          [Call('a', 0, 'ok', n)],
          [Trace('a', 0, 0, 'W', 0, 1, 2, 0, 1, 2),
           Trace('a', 0, 0, 'W', 1, 3, 4, 1, n - 1, 10)], (2, 0, 10))
for n in (20, 19):
    check('P95 请求数' + str(n), '每个请求两枚同刻收包，末次时延从 2 开始递增，P95 均取第 19 项',
          [Call(str(i), 0, 'ok', 2) for i in range(n)],
          [Trace(str(i), 0, 0, 'W', 1, 0, 1, 0, 2, i + 2) for i in reversed(range(n))],
          (30, 0, 20))
check('空窗', '无提交时通过率与空总体分位数均为 None', [], [])
smoke('重放')
print('未满足合同的用例', failures)


def test_contract():
    assert not failures, failures
