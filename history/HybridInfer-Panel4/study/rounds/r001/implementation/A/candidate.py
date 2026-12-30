from hybridinfer.core.cache import _probe_offset


def invalidate(self, roots):
    """Remove cached descendants, in LRU order. Active references stay valid."""
    if not isinstance(roots, list) or any(
            type(k) is not bytes or not k or len(k) % 4 for k in roots):
        raise ValueError("expected a list of nonempty encoded prefixes")
    entries = self.entries
    if not entries or not roots:
        return []
    first = roots[0]
    other = None
    if len(roots) >= 2 and all(len(r) == len(first) for r in roots):
        other = next((r for r in roots if r != first), first)
    if other is None or other == first:
        prefix = first if len(roots) == 1 or other == first else tuple(roots)
        removed = [key for key in entries if key.startswith(prefix)]
    else:
        offset = 0 if first[:4] != other[:4] else _probe_offset(first, other)
        buckets = {}
        for root in roots:
            token = root[offset:offset + 4]
            seen = buckets.get(token)
            if seen is None:
                buckets[token] = root
            elif type(seen) is bytes:
                buckets[token] = [seen, root]
            else:
                seen.append(root)
        for token, bucket in buckets.items():
            if type(bucket) is list:
                buckets[token] = tuple(bucket)
        removed = []
        for key in entries:
            bucket = buckets.get(key[offset:offset + 4])
            if bucket and key.startswith(bucket):
                removed.append(key)
    for key in removed:
        self.pages.drop(entries.pop(key).page)
    return removed
