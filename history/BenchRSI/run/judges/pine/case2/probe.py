"""离线合同复核。执行 py -3.10 -B probe.py。"""
import sys
from fractions import Fraction
from engine import Card, Chunk, Request, latency, report, sample


def reference_latency(req):
    first = req.chunks[0]
    # 每段用 (毫秒, 次数) 表示，允许同一毫秒多次出现。
    intervals = []
    for a, b in zip(req.chunks, req.chunks[1:]):
        intervals.extend([(b.ms - a.ms, 1), (0, b.accepted)])
    k = (99 * sum(count for _, count in intervals) + 99) // 100
    for delay, count in sorted(intervals):
        if k <= count:
            return first.ms - req.start_ms, delay
        k -= count
    return first.ms - req.start_ms, 0


def check(title, cards, deviations=()):
    # 完整 TP 记录只读 rank 0。各副本的 key 允许相同。
    rows = [r for c in cards if c.rank == 0 for r in c.requests]
    span = max(r.chunks[-1].ms for r in rows) - min(r.start_ms for r in rows)
    tried = sum(c.proposed for r in rows for c in r.chunks)
    kept = sum(c.accepted for r in rows for c in r.chunks)
    timings = [reference_latency(r) for r in rows]
    passed = [r for r, (t, p) in zip(rows, timings) if t <= 75 and p <= 30]
    tokens = sum(1 + c.accepted for r in passed for c in r.chunks)
    ratio = Fraction(kept, tried) if tried else Fraction(0)
    rate = Fraction(1000 * tokens, span * len(cards))
    expected = dict(延迟=timings, requests=len(rows), passed=len(passed),
                    acceptance=float(ratio), goodput=float(rate),
                    ready=ratio >= Fraction(7, 10) and rate >= 90)
    actual = dict(延迟=[latency(r) for r in rows], **report(cards))
    diff = tuple(k for k in expected if expected[k] != actual[k])
    print(title, f'获准/提出={kept}/{tried} 达标输出={tokens} 卡毫秒={span*len(cards)}')
    print('合同', expected)
    print('实测', actual, '偏差', diff)
    assert diff == deviations, (title, diff)


def single(*rows):
    return [Card(0, 0, rows)]


def pair(widths):
    return [Card(i, rank, (Request(0, 0, (Chunk(10, 0, 0), Chunk(20, p, h))),))
            for i, (width, p, h) in enumerate(zip(widths, [2, 4], [1, 3]))
            for rank in range(width)]


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    check('入口通过', single(Request(1, 0, (Chunk(10, 0, 0), Chunk(20, 1, 1)))))
    check('入口未通过，默认样本', sample())
    check('仅首枚，无草稿', sample((1,), 1))
    for last in (42, 41):
        row = Request(0, 0, (Chunk(10, 0, 0), Chunk(41, 98, 98), Chunk(last, 0, 0)))
        check(f'A 末块时刻 {last}', single(row),
              ('延迟', 'passed', 'goodput', 'ready') if last == 41 else ())
    for w in [(1, 1), (1, 2), (2, 1)]:
        deviations = {(1, 1): (), (1, 2): ('acceptance', 'ready'),
                      (2, 1): ('acceptance',)}[w]
        check(f'B 布局 {w}', pair(w), deviations)
    check('B 卡顺序反转', pair((1, 2))[::-1], ('acceptance', 'ready'))
    check('B 合成输入', sample((1, 2)), ('acceptance', 'ready'))
    p = 2000000000000003
    for h in [1400000000000001, 1400000000000002, 1400000000000003]:
        row = Request(0, 0, (Chunk(1, 0, 0), Chunk(2, p, h)))
        check(f'C 10*获准-7*提出={10*h-7*p}', single(row),
              ('ready',) if 10*h-7*p == -1 else ())
    fast = Request(0, 10, (Chunk(85, 0, 0), Chunk(115, 3, 3)))
    slow = Request(1, 0, (Chunk(76, 0, 0), Chunk(150, 7, 4)))
    check('边界达标请求', single(fast))
    check('超限请求定义计时两端，交换 TP 记录顺序',
          [Card(0, 0, (fast, slow)), Card(0, 1, (slow, fast))])
    check('两项恰好等于阈值',
          single(Request(0, 0, (Chunk(70, 0, 0), Chunk(100, 10, 7)))))

