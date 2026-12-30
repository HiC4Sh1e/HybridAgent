from collections import Counter
import sys


def _delivery_ranks(positive, size, span):
    """Nearest ranks, including all implicit zero gaps, counted from the right."""
    ranks = [(q, (100 - q) * size // 100) for q in (100, 99, 95, 90, 50)]
    length = len(positive)
    if ranks[1][1] >= length:
        return {q: max(positive, default=0) / 1e6 if q == 100 else 0.0
                for q, _ in ranks}
    if (length >= 1024 and span < sys.hash_info.modulus
            and len(set(positive[:256])) <= 32):
        counts = Counter(positive)
        if len(counts) <= length // 16:
            result = dict.fromkeys((q for q, _ in ranks), 0.0)
            seen = cursor = 0
            for value in sorted(counts, reverse=True):
                seen += counts[value]
                while cursor < len(ranks) and ranks[cursor][1] < seen:
                    result[ranks[cursor][0]] = value / 1e6
                    cursor += 1
                if cursor == len(ranks):
                    break
            return result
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
    stats = _delivery_ranks(positive, size, previous - first) if size else dict.fromkeys((50, 90, 95, 99, 100))
    try:
        tpot = (previous - first) / 1e6 / size if size else None
    except OverflowError:
        tpot = ((previous - first) / size) / 1e6
    return dict(ttft_ms=(first - start) / 1e6, elapsed_ms=(end - start) / 1e6,
                tpot_ms=tpot, delivery_count=len(deliveries), itl_samples=size,
                max_gap_ms=stats[100],
                **{f"{name}_p{q}_ms": stats[q] for name in ("token_gap", "itl")
                   for q in (50, 90, 95, 99)})
