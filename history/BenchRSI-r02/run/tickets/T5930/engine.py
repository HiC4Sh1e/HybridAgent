"""Offline reducer for a sharded streaming service."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import groupby
from operator import itemgetter


@dataclass(frozen=True)
class Call:
    key: str
    issued: int
    status: str
    size: int = 1024


@dataclass(frozen=True)
class Trace:
    key: str
    attempt: int
    base: int
    worker: str
    batch: int
    begin: int
    end: int
    offset: int
    count: int
    received: int | None


def _rows(traces, clocks):
    for t in traces:
        delta = clocks[t.worker]
        yield (t.worker, t.begin + delta, t.end + delta,
               t.key, t.attempt, t.offset + t.base, t.count, t.received)


def _marks(worker, start, stop, window):
    left, right = window
    if start < right and stop > left:
        yield max(left, start), worker, 1
        yield min(right, stop), worker, -1


def _busy(changes, left):
    area = 0
    live = Counter()
    last = left
    for at, group in groupby(sorted(changes), key=itemgetter(0)):
        area += (at - last) * sum(x > 0 for x in live.values())
        for _, worker, sign in group:
            live[worker] += sign
        last = at
    return area


def _merge(traces, clocks, window):
    streams = defaultdict(set)
    boundaries = set()
    produced = 0
    for worker, start, stop, key, attempt, pos, n, receipt in _rows(traces, clocks):
        boundaries.update(_marks(worker, start, stop, window))
        if window[0] <= stop < window[1]:
            produced += n
        if receipt is not None:
            streams[key].add((receipt, attempt, pos, pos + n))
    return streams, produced, _busy(boundaries, window[0])


def _releases(packets):
    waiting = {}
    cursor = 0
    for at, group in groupby(sorted(packets), key=itemgetter(0)):
        for _, _, lo, hi in group:
            if hi > cursor:
                waiting[lo] = hi
        before = cursor
        for lo in sorted(waiting):
            if lo > cursor:
                break
            cursor = max(cursor, waiting.pop(lo))
        if cursor != before:
            yield at, cursor - before


def _percentile(hist, pct):
    rank = (sum(hist.values()) * pct + 99) // 100
    for value in sorted(hist):
        rank -= hist[value]
        if rank <= 0:
            return value
    return None


def _measure(call, packets):
    first = prev = None
    total = 0
    gaps = Counter()
    for at, width in _releases(packets):
        if first is None:
            first = at
        else:
            gaps[at - prev] += 1
        gaps[0] += width - 1
        prev = at
        total += width
    if total != call.size:
        return None
    return first - call.issued, _percentile(gaps, 99), prev - call.issued


def report(calls, traces, clocks, window, limits):
    streams, produced, busy = _merge(traces, clocks, window)
    left, right = window
    submitted = finished = qualified = useful = 0
    samples = {}
    latency = Counter()
    for call in calls:
        if not left <= call.issued < right:
            continue
        submitted += 1
        row = None
        if call.status == "ok":
            row = _measure(call, streams[call.key])
        samples[call.key] = row
        if row is None:
            continue
        finished += 1
        latency[row[2]] += 1
        if all(value <= cap for value, cap in zip(row, limits)):
            qualified += 1
            useful += call.size
    seconds = (right - left) / 1000
    return dict(samples=samples, submitted=submitted, finished=finished,
                qualified=qualified, pass_rate=qualified / submitted if submitted else None,
                p95_ms=_percentile(latency, 95), good_tps=useful / seconds,
                worker_ms=busy, generated_tps=produced / seconds)
