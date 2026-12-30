"""从当前目录运行 py -3.10 -B probe.py。仅回放合成日志。"""
import sys
from fractions import Fraction
from engine import Card, Request, Chunk, latency, report, sample


def reference_latency(req):
    # 每块一个目标输出，块内额外的草稿输出各产生一个零间隔。
    chunks = req.chunks
    between = sorted(b.ms - a.ms for a, b in zip(chunks, chunks[1:]))
    internal = sum(c.accepted for c in chunks)
    rank = (99 * (len(between) + internal) + 99) // 100
    p99 = 0 if rank <= internal else between[rank - internal - 1]
    return chunks[0].ms - req.start_ms, p99


def compare(label, cards, diff=()):
    # 合同保证各副本的 rank 0 持有本副本全部请求。
    rows = [r for card in cards if card.rank == 0 for r in card.requests]
    elapsed = max(r.chunks[-1].ms for r in rows) - min(r.start_ms for r in rows)
    proposed = sum(c.proposed for r in rows for c in r.chunks)
    accepted = sum(c.accepted for r in rows for c in r.chunks)
    passed = tokens = 0
    for r in rows:
        ttft, p99 = reference_latency(r)
        if ttft <= 75 and p99 <= 30:
            passed += 1
            tokens += len(r.chunks) + sum(c.accepted for c in r.chunks)
    ratio = Fraction(accepted, proposed) if proposed else Fraction(0)
    rate = Fraction(tokens * 1000, elapsed * len(cards))
    expected = dict(requests=len(rows), passed=passed, acceptance=float(ratio),
                    goodput=float(rate), ready=ratio >= Fraction(7, 10) and rate >= 90)
    actual = report(cards)
    print(label, '逻辑获准/提出', (accepted, proposed), '达标输出', tokens, '时长毫秒', elapsed)
    print('  期望', expected, '实际', actual)
    assert {k for k in expected if expected[k] != actual[k]} == set(diff)
    reordered = [c._replace(requests=c.requests[::-1]) for c in cards[::-1]]
    assert report(reordered) == actual == report(cards)


def single(label, chunks, diff=(), latency_diff=False):
    req = Request(0, 0, tuple(Chunk(*row) for row in chunks))
    ref, got = reference_latency(req), latency(req)
    print(label, '首延迟与P99 期望', ref, '实际', got)
    assert (ref != got) == latency_diff
    compare(label, [Card(0, 0, (req,))], diff)


if __name__ == '__main__':
    if not sys.stdout.isatty() and hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    for layout in [(1, 1), (1, 2), (2, 1)]:
        errors = {(1, 1): (), (1, 2): ('acceptance', 'ready'), (2, 1): ('acceptance',)}
        compare('A 默认长度 ' + str(layout), sample(layout), errors[layout])
    for widths in [(1, 1), (2, 1)]:
        cards = []
        for replica, width in enumerate(widths):
            row = Request(0, 0, (Chunk(1, 0, 0), Chunk(20, 2, 1 + replica)))
            cards.extend(Card(replica, rank, (row,)) for rank in range(width))
        compare('A 两请求 ' + str(widths), cards,
                ('acceptance', 'ready') if widths == (2, 1) else ())

    prefix = [(10, 0, 0), (41, 98, 98)]
    single('B 同时交付', prefix + [(41, 0, 0)], ('passed', 'goodput', 'ready'), True)
    single('B 末块延后1毫秒', prefix + [(42, 0, 0)])
    single('B 仅99个间隔', [(10, 0, 0), (41, 97, 97), (41, 0, 0)])

    hits = 1400000000000002
    for trials in (2000000000000002, 2000000000000003, 2000000000000004):
        delta = 10 * hits - 7 * trials
        print('C 整数判据 10 × 获准数 - 7 × 提出数 =', delta)
        single('C 大整数边界', [(1, 0, 0), (20, trials, hits)],
               ('ready',) if delta == -1 else ())

    single('无草稿单输出', [(75, 0, 0)])
    single('双指标恰达标', [(70, 0, 0), (100, 10, 7)])
    compare('首延迟与P99边界及超限请求', [Card(0, 0, (
        Request(0, 5, (Chunk(80, 0, 0), Chunk(110, 4, 3))),
        Request(1, 0, (Chunk(76, 0, 0), Chunk(120, 6, 1))),
    ))])

