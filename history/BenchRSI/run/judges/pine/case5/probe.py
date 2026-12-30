"""运行 py -3.10 -B probe.py，以逻辑请求和逐 token 时间线复算指标。"""
from fractions import Fraction

from engine import Card, Chunk, Request, latency, report, sample


def reference_latency(req):
    times = [c.ms for c in req.chunks for _ in range(c.accepted + 1)]
    gaps = sorted(b - a for a, b in zip(times, times[1:]))
    rank = (99 * len(gaps) + 99) // 100
    return times[0] - req.start_ms, gaps[rank - 1] if gaps else 0


def reference_report(cards):
    rows = [r for card in cards if card.rank == 0 for r in card.requests]
    ok = []
    for r in rows:
        ttft, p99 = reference_latency(r)
        if ttft <= 75 and p99 <= 30:
            ok.append(r)
    proposed = sum(c.proposed for r in rows for c in r.chunks)
    accepted = sum(c.accepted for r in rows for c in r.chunks)
    ratio = Fraction(accepted, proposed) if proposed else Fraction(0)
    count = sum(1 + c.accepted for r in ok for c in r.chunks)
    elapsed = max(r.chunks[-1].ms for r in rows) - min(r.start_ms for r in rows)
    rate = Fraction(1000 * count, elapsed * len(cards))
    return dict(requests=len(rows), passed=len(ok), acceptance=float(ratio),
                goodput=float(rate), ready=ratio >= Fraction(7, 10) and rate >= 90)


def compare(name, cards, differences):
    expected = reference_report(cards)
    observed = report(cards)
    print(name, '预期', expected, '实测', observed)
    assert {k for k in expected if expected[k] != observed[k]} == differences


def case_times():
    for second in (5, 6):
        times = [5] + list(range(second, second + 99)) + [second + 129]
        req = Request(0, 0, tuple(Chunk(t, 0, 0) for t in times))
        print('前两块时刻', times[:2], '延迟预期', reference_latency(req), '实测', latency(req))
        tied = second == 5
        assert reference_latency(req) == (5, 1)
        assert latency(req) == (5, 31 if tied else 1)
        compare('P99 同时交付' if tied else 'P99 严格递增对照',
                [Card(0, 0, (req,))], {'passed', 'goodput'} if tied else set())


def case_widths():
    for layout in ((1, 2), (1, 1), (2, 2)):
        cards = []
        for replica, width in enumerate(layout):
            req = Request(0, 0, (Chunk(10, 0, 0), Chunk(20, 5, (1, 5)[replica])))
            cards.extend(Card(replica, rank, (req,)) for rank in range(width))
        compare('副本卡数 ' + str(layout), cards,
                {'acceptance', 'ready'} if layout == (1, 2) else set())


def controls():
    for length in (1, 2, 1024):
        compare('等宽样例，长度 ' + str(length), sample((2, 2), length), set())
    ok = Request(0, 0, (Chunk(75, 0, 0), Chunk(105, 4, 4)))
    slow = Request(1, 100, (Chunk(176, 0, 0), Chunk(190, 6, 0)))
    compare('达标边界、超时请求和乱序日志',
            [Card(0, 0, (ok, slow)), Card(0, 1, (slow, ok))], set())


if __name__ == '__main__':
    case_times()
    case_widths()
    controls()
