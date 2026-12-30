import json
from collections import Counter, defaultdict
from typing import NamedTuple


class Chunk(NamedTuple):
    ms: int
    proposed: int
    accepted: int


class Request(NamedTuple):
    key: int
    start_ms: int
    chunks: tuple[Chunk, ...]


class Card(NamedTuple):
    replica: int
    rank: int
    requests: tuple[Request, ...]


def latency(req):
    initial, *tail = req.chunks
    prev = initial.ms
    gaps = Counter()
    for chunk in tail:
        gaps.update({chunk.ms - prev: 1, 0: chunk.accepted})
        prev = chunk.ms
    remaining = sum(gaps.values()) // 100
    for delay in sorted(gaps, reverse=True):
        remaining -= gaps[delay]
        if remaining < 0:
            return initial.ms - req.start_ms, delay
    return initial.ms - req.start_ms, 0


def _collect(cards):
    streams = {}
    rounds = Counter()
    for card in cards:
        streams.update((r.key, r) for r in card.requests)
        rounds.update((c.proposed, c.accepted) for r in card.requests for c in r.chunks)
    tried = sum(k * count for (k, _), count in rounds.items())
    kept = sum(h * count for (_, h), count in rounds.items())
    return streams.values(), tried, kept


def report(cards):
    pools = defaultdict(list)
    for card in cards:
        pools[card.replica].append(card)
    requests = []
    trials = hits = 0
    for pool in pools.values():
        rows, n, a = _collect(pool)
        requests.extend(rows)
        trials += n
        hits += a
    begin = min(r.start_ms for r in requests)
    end = max(r.chunks[-1].ms for r in requests)
    passed = tokens = 0
    for req in requests:
        ttft, p99 = latency(req)
        if ttft <= 75 and p99 <= 30:
            passed += 1
            tokens += sum(1 + c.accepted for c in req.chunks)
    rate = 1000 * tokens / ((end - begin) * len(cards))
    ratio = hits / trials if trials else 0.0
    return dict(requests=len(requests), passed=passed, acceptance=ratio,
                goodput=rate, ready=ratio >= 0.70 and rate >= 90)


def sample(layout=(2, 2), length=1024):
    cards = []
    for replica, width in enumerate(layout):
        batch = []
        for lane in range(2):
            start = 35 * replica + 9 * lane
            t = start + 50
            log = [Chunk(t, 0, 0)]
            left = length - 1
            while left:
                t += 16
                hit = min(2, left - 1)
                log.append(Chunk(t, 2 if replica % 2 else 4, hit))
                left -= hit + 1
            batch.append(Request(lane, start, tuple(log)))
        cards.extend(Card(replica, rank, tuple(batch)) for rank in range(width))
    return cards


if __name__ == "__main__":
    print(json.dumps(report(sample())))
