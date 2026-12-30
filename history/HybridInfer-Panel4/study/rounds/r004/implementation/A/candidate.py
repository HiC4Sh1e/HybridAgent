import numpy as np


def batch_gaps(traces):
    """Pooled within-request token gap p50, p90, p99 and max, in integer ns."""
    if type(traces) is not list or not traces:
        raise ValueError("empty or malformed traces")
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
