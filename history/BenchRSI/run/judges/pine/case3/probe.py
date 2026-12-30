"""在当前目录执行 py -3.10 -B probe.py。只用合成记录核对离线接口。"""
import sys
sys.dont_write_bytecode = True
from fractions import Fraction
from engine import Card, Chunk, Request, latency, report, sample


def intervals(req):
    # 逐个展开真正交付的 token 时间，不复用引擎的直方图算法。
    times = [chunk.ms for chunk in req.chunks for _ in range(chunk.accepted + 1)]
    return sorted(b - a for a, b in zip(times, times[1:]))


def reference(req):
    gaps = intervals(req)
    k = (99 * len(gaps) + 99) // 100
    return req.chunks[0].ms - req.start_ms, gaps[k - 1] if k else 0


def audit(name, cards):
    # 协议保证每个副本的 0 号卡有该副本完整的请求日志。
    rows = [r for card in cards if card.rank == 0 for r in card.requests]
    start = min(r.start_ms for r in rows)
    end = max(r.chunks[-1].ms for r in rows)
    passed = tokens = accepted = proposed = 0
    for r in rows:
        first, p99 = reference(r)
        if first <= 75 and p99 <= 30:
            passed += 1
            tokens += 1 + len(intervals(r))
        accepted += sum(c.accepted for c in r.chunks)
        proposed += sum(c.proposed for c in r.chunks)
    ratio = Fraction(accepted, proposed) if proposed else Fraction(0)
    rate = Fraction(tokens * 1000, (end - start) * len(cards))
    expected = dict(requests=len(rows), passed=passed, acceptance=float(ratio),
                    goodput=float(rate), ready=ratio >= Fraction(7, 10) and rate >= 90)
    observed = report(cards)
    print(name, '获准/提出', (accepted, proposed), '达标输出', tokens,
          '毫秒区间', (start, end), '总卡数', len(cards))
    print('  基准', expected)
    print('  实测', observed)
    print('  差异', [key for key in expected if expected[key] != observed[key]])


def single(*reqs):
    return [Card(0, 0, reqs)]


def main():
    if hasattr(sys.stdout, 'reconfigure') and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding='utf-8')
    audit('默认入口', sample())
    for second in (51, 50):
        r = Request(0, 0, (Chunk(50, 0, 0), Chunk(second, 0, 0), Chunk(90, 98, 98)))
        gaps = intervals(r)
        print('P99 第二块时刻', second, '间隔数', len(gaps), '零间隔数', gaps.count(0),
              '末三项', gaps[-3:], '期望', reference(r), '实测', latency(r))
        audit('P99 对照' if second == 51 else 'P99 同时交付', single(r))

    for layout in ((2, 2), (1, 2), (2, 1)):
        cards = sample(layout)
        audit('TP ' + str(layout), cards)
        if layout == (1, 2):
            cards = [c._replace(requests=c.requests[::-1]) if c.rank else c
                     for c in reversed(cards)]
            audit('TP 反转卡序和非主卡请求顺序', cards)

    only = Request(0, 0, (Chunk(75, 0, 0),))
    print('单 token', '期望', reference(only), '实测', latency(only))
    audit('无草稿', single(only))
    edge = Request(1, 0, (Chunk(75, 0, 0), Chunk(100, 10, 7)))
    audit('两项 ready 阈值取等', single(edge))
    r1 = Request(1, 10, (Chunk(85, 0, 0), Chunk(115, 3, 3)))
    r2 = Request(2, 0, (Chunk(76, 0, 0), Chunk(120, 7, 0)))
    audit('延迟边界与超时请求共同计量', single(r1, r2))


if __name__ == '__main__':
    main()

