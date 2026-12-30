"""仅回放当前目录 engine.py，按合同独立计算各项指标。"""
from fractions import Fraction
from engine import Card, Request, Chunk, latency, report, sample


def reference(req):
    chunks = req.chunks
    # 每个非首块贡献一个跨块间隔，块内额外贡献 accepted 个零。
    between = sorted(b.ms - a.ms for a, b in zip(chunks, chunks[1:]))
    zeros = sum(c.accepted for c in chunks)
    n = zeros + len(between)

    def nearest(p):
        rank = (p * n + 99) // 100
        return 0 if rank <= zeros else between[rank - zeros - 1]

    return (chunks[0].ms - req.start_ms,
            sum(between) / n if n else 0, nearest(50), nearest(90),
            nearest(99), max(between, default=0), n + 1)


def replay(name, cards):
    print("\n", name)
    rows = [r for c in cards if c.rank == 0 for r in c.requests]
    dt = max(r.chunks[-1].ms for r in rows) - min(r.start_ms for r in rows)
    proposed = kept = tokens = passed = 0
    for r in rows:
        ttft, avg, p50, p90, p99, worst, size = reference(r)
        p = sum(c.proposed for c in r.chunks)
        h = sum(c.accepted for c in r.chunks)
        proposed += p
        kept += h
        if ttft <= 75 and p99 <= 30:
            passed += 1
            tokens += size
        print("首延迟、间隔均值/P50/P90/P99/最大(ms)", (ttft, avg, p50, p90, p99, worst),
              "实际 latency", latency(r), "提出/获准/交付", (p, h, size))
    acc = Fraction(kept, proposed or 1)
    rate = Fraction(1000 * tokens, dt * len(cards))
    expected = dict(requests=len(rows), passed=passed, acceptance=float(acc),
                    goodput=float(rate), ready=acc >= Fraction(7, 10) and rate >= 90)
    actual = report(cards)
    print("卡数、整轮毫秒、达标 token", (len(cards), dt, tokens),
          "精确接受率、吞吐", str(acc), str(rate))
    print("合同", expected, "实测", actual)
    return expected == actual


def one(*rows):
    return [Card(0, 0, rows)]


def tp(widths, reverse=False):
    cards = [Card(i, j, (Request(0, 0, (Chunk(10, 0, 0), Chunk(20, 5, (1, 5)[i]))),))
             for i, width in enumerate(widths) for j in range(width)]
    return cards[::-1] if reverse else cards


if __name__ == "__main__":
    assert replay("默认回放", sample())
    assert replay("等宽对照", tp((1, 1)))
    replay("A 异宽", tp((1, 2)))
    replay("A 反转卡序", tp((1, 2), True))
    for end in (42, 41):
        row = Request(0, 0, (Chunk(10, 0, 0), Chunk(41, 98, 98), Chunk(end, 0, 0)))
        replay("B 末次交付 " + str(end), one(row))
    for p in (10**17, 10**17 + 1):
        replay("C 接受率，提出 " + str(p),
               one(Request(0, 0, (Chunk(10, 0, 0), Chunk(20, p, 7 * 10**16)))))
    h = 9 * 10**14 + 6
    for d in (10**16 + 88, 10**16 + 89):
        replay("C 吞吐，时长 " + str(d),
               one(Request(0, 0, (Chunk(10, 0, 0), Chunk(d, h, h)))))
    ok = Request(0, 0, (Chunk(70, 0, 0), Chunk(100, 10, 7)))
    late = Request(1, 100, (Chunk(176, 0, 0), Chunk(200, 10, 0)))
    assert replay("双指标取等，P99 为 30", one(ok))
    assert replay("纳入超时请求", one(ok, late))
    assert replay("首延迟取等、单 token、无草稿", one(Request(0, 0, (Chunk(75, 0, 0),))))
