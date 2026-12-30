def _probe_offset(first, second):
    """Find one discriminating token. Equal bytes at that offset still need a full check."""
    if first[-4:] != second[-4:]:
        return len(first) - 4
    lo, hi = 0, len(first) // 4
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if second.startswith(first[lo*4:mid*4], lo*4):
            lo = mid
        else:
            hi = mid
    return lo * 4


def match_many(self, keys):
    """Return longest matches and replay every touch in admission order."""
    entries = self.entries
    if not keys or not entries:
        return [None] * len(keys)
    hits = [None] * len(keys)
    if len(keys) == 1 or len(entries) <= 8:
        for i, query in enumerate(keys):
            best = -1
            for key in reversed(entries):
                if best < len(key) <= len(query) and query.startswith(key):
                    best, hits[i] = len(key), key
                    if best == len(query):
                        break
    else:
        by_length = {}
        for key in entries:
            by_length.setdefault(len(key), []).append(key)
        for size in sorted(by_length, reverse=True):
            group = by_length[size]
            rows = [i for i, q in enumerate(keys) if hits[i] is None and len(q) >= size]
            if not rows:
                continue
            buckets = None
            if len(group) >= 16 and len(rows) > 1:
                off = _probe_offset(group[0], group[1])
                buckets = {}
                for key in group:
                    buckets.setdefault(key[off:off+4], []).append(key)
            for i in rows:
                query = keys[i]
                candidates = group if buckets is None else buckets.get(query[off:off+4], ())
                for key in candidates:
                    if query.startswith(key):
                        hits[i] = key
                        break
    for i, key in enumerate(hits):
        if key is not None:
            entries.move_to_end(key)
            hits[i] = entries[key]
    return hits
