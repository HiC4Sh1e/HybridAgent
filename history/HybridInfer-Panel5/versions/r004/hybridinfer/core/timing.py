"""Host-side token delivery metrics."""
from math import isfinite

import numpy as np


def round_timing(packets, speculative=None, *, engine=False):
    """Mean first-to-last delivery time per decode round, excluding prefill.

    Model loop packets map to one decode each. A multiprocess engine can
    combine deliveries, so prefer its verification histogram to packet count.
    """
    if (any(type(k) is not int or k < 1 or not isfinite(t) for t, k in packets)
            or any(b[0] < a[0] for a, b in zip(packets, packets[1:]))):
        raise ValueError("invalid delivery timeline")
    count = sum(k for _, k in packets)
    if count <= 1:
        return dict(itl_ms=None, decode_rounds=0, tokens_per_round=None,
                    itl_source="no_decode", itl_estimated=False)
    speculative = speculative or {}
    estimated = False
    if "rounds" in speculative:
        rounds, source = len(speculative["rounds"]), "model_rounds"
    elif speculative.get("acceptance_histogram"):
        histogram = speculative["acceptance_histogram"]
        if any(type(x) is not int or x < 0 for x in histogram):
            raise ValueError("invalid verification histogram")
        rounds, source = sum(histogram), "verification_histogram"
        if speculative.get("num_spec_steps", rounds) != rounds:
            raise ValueError("inconsistent verification count")
    elif speculative.get("num_spec_steps"):
        rounds, source = speculative["num_spec_steps"], "verification_steps"
    elif engine:
        rounds, source, estimated = len(packets)-1, "packet_estimate", True
    else:
        rounds, source = len(packets)-1, "one_step_per_delivery"
    span = packets[-1][0] - packets[0][0]
    if type(rounds) is not int or rounds < 0 or span < 0:
        raise ValueError("invalid round count or delivery span")
    return dict(itl_ms=span/rounds if rounds and len(packets) > 1 else None,
                tokens_per_round=(count-1)/rounds if rounds else None,
                decode_rounds=rounds if rounds or not estimated else None,
                itl_source=source, itl_estimated=estimated)


def _delivery_ranks(positive, size):
    """Nearest ranks, including all implicit zero gaps, counted from the right."""
    ranks = [(q, (100 - q) * size // 100) for q in (100, 99, 95, 90, 50)]
    length = len(positive)
    if ranks[1][1] >= length:
        return {q: max(positive, default=0) / 1e6 if q == 100 else 0.0
                for q, _ in ranks}
    positive.sort()
    return {q: positive[-1 - offset] / 1e6 if offset < length else 0.0
            for q, offset in ranks}


def delivery_stats(deliveries, start, end, tokens):
    """Delivery gaps by token, distinct from the mean decode-round ITL."""
    if type(tokens) is not int or tokens <= 0 or not deliveries:
        raise ValueError("invalid delivery count")
    packets = iter(deliveries)
    try:
        first, count = next(packets)
    except (TypeError, StopIteration) as exc:
        raise ValueError("invalid first packet") from exc
    if type(first) is not int or first < 0 or type(count) is not int or count < 1:
        raise ValueError("invalid first packet")
    if not 0 <= start <= first:
        raise ValueError("invalid start time")
    single = tokens == len(deliveries)
    one = 1
    if single and count != one:
        raise ValueError("unexpected first count")
    previous = first
    positive = []
    try:
        for stamp, n in packets:
            if type(stamp) is not int or stamp < previous:
                raise ValueError("invalid packet time")
            if single:
                if n is not one and (type(n) is not int or n != one):
                    raise ValueError("unexpected packet count")
            else:
                if type(n) is not int or n < 1:
                    raise ValueError("invalid packet count")
                count += n
            if stamp > previous:
                positive.append(stamp - previous)
            previous = stamp
    except TypeError as exc:
        raise ValueError("invalid packet") from exc
    if previous > end or (not single and count != tokens):
        raise ValueError("inconsistent delivery timeline")
    size = tokens - 1
    stats = _delivery_ranks(positive, size) if size else dict.fromkeys((50, 90, 95, 99, 100))
    try:
        tpot = (previous - first) / 1e6 / size if size else None
    except OverflowError:
        tpot = ((previous - first) / size) / 1e6
    return dict(ttft_ms=(first - start) / 1e6, elapsed_ms=(end - start) / 1e6,
                tpot_ms=tpot, delivery_count=len(deliveries), itl_samples=size,
                max_gap_ms=stats[100],
                **{f"{name}_p{q}_ms": stats[q] for name in ("token_gap", "itl")
                   for q in (50, 90, 95, 99)})


def batch_gaps(traces, *, route=None, shrinking=False):
    """Pooled within-request token gap p50, p90, p99 and max, in integer ns."""
    if type(traces) is not list or not traces:
        raise ValueError("empty or malformed traces")
    # The hint only bypasses a possible double scan. Always validate the payload.
    if route is None or route.select(shrinking) == "X":
        c = None
        high = 0
        for row in traces:
            if type(row) is not list or not row:
                raise ValueError("empty or malformed row")
            it = iter(row)
            first = next(it)
            if type(first) is not tuple or len(first) != 2:
                raise ValueError("bad packet")
            prev, count = first
            if type(prev) is not int or prev < 0 or type(count) is not int or count <= 0:
                raise ValueError("bad fields")
            if c is None:
                c = count
            if count < 100:
                break
            for pair in it:
                if type(pair) is not tuple or len(pair) != 2:
                    raise ValueError("bad packet")
                stamp, count = pair
                if type(stamp) is not int or stamp < prev:
                    raise ValueError("bad timestamp")
                if count is not c:
                    if type(count) is not int or count <= 0:
                        raise ValueError("bad count")
                    if count < 100:
                        break
                diff = stamp - prev
                if diff > high:
                    high = diff
                prev = stamp
            else:
                if prev >= 2**60:
                    raise ValueError("timestamp overflow")
                continue
            break
        else:
            return 0, 0, 0, high

    positive = []
    add = positive.append
    total = -len(traces)
    for row in traces:
        if type(row) is not list or not row:
            raise ValueError("bad row")
        it = iter(row)
        first = next(it)
        if type(first) is not tuple or len(first) != 2:
            raise ValueError("bad packet")
        prev, base = first
        if type(prev) is not int or prev < 0 or type(base) is not int or base <= 0:
            raise ValueError("bad fields")
        total += len(row) * base
        for pair in it:
            if type(pair) is not tuple or len(pair) != 2:
                raise ValueError("bad packet")
            stamp, count = pair
            if type(stamp) is not int or stamp < prev:
                raise ValueError("bad timestamp")
            if count is not base:
                if type(count) is not int or count <= 0:
                    raise ValueError("bad count")
                total += count - base
            if stamp > prev:
                add(stamp - prev)
            prev = stamp
        if prev >= 2**60:
            raise ValueError("timestamp overflow")
    if total == 0:
        return (None,) * 4
    m = len(positive)
    indices = [m - 1 - d * total // 100 for d in (50, 10, 1, 0)]
    if indices[2] < 0:
        return 0, 0, 0, max(positive, default=0)
    if m < 2048:
        positive.sort()
        values = positive
    else:
        values = np.asarray(positive, dtype=np.int64)
        values.partition(sorted({i for i in indices if i >= 0}))
    return tuple(int(values[i]) if i >= 0 else 0 for i in indices)
