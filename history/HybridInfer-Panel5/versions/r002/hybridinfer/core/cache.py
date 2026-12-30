"""Fixed-capacity window pages and exact-token prefix matching."""
from collections import OrderedDict
from dataclasses import dataclass
from array import array

import torch


def encode_ids(ids, cfg):
    if isinstance(ids, torch.Tensor):
        if ids.ndim != 1:
            raise ValueError("expected a 1-D sequence of IDs")
        ids = ids.tolist()
    try:
        tokens = array("I", ids)
    except (TypeError, OverflowError) as e:
        raise ValueError("token IDs must be non-negative integers") from e
    if not 0 < len(tokens) <= cfg.max_seq_len:
        raise ValueError("empty prompt or context length exceeded")
    if max(tokens) >= cfg.vocab_size:
        raise ValueError("token outside model vocabulary")
    return tokens.tobytes()


def decode_ids(key):
    ids = array("I")
    ids.frombytes(key)
    return ids.tolist()


@dataclass
class Cursor:
    page: int
    length: int
    anchor: torch.Tensor
    fresh: bool = True


class WindowPages:
    """One page per live sliding window. Long prefixes need no discarded K/V."""
    def __init__(self, cfg, device, dtype):
        self.capacity = cfg.max_batch_size + cfg.prefix_capacity
        self.data = torch.zeros((self.capacity, cfg.layers, 2, cfg.heads, cfg.window,
                                 cfg.dim // cfg.heads), device=device, dtype=dtype)
        self.refs = [0] * self.capacity
        self.free = list(range(self.capacity-1, -1, -1))
        self.copies = 0

    def acquire(self):
        if not self.free:
            raise RuntimeError("no window pages available")
        i = self.free.pop()
        self.refs[i] = 1
        return i

    def share(self, index):
        if self.refs[index] <= 0:
            raise RuntimeError("attempt to share a released page")
        self.refs[index] += 1
        return index

    def drop(self, index):
        if self.refs[index] <= 0:
            raise RuntimeError("page released twice")
        self.refs[index] -= 1
        if not self.refs[index]:
            self.free.append(index)

    def writable(self, index):
        if self.refs[index] == 1:
            return index
        # Readers keep the original. The caller commits an entire fresh
        # window, so copying the old page to the new one is unnecessary.
        result = self.acquire()
        self.drop(index)
        self.copies += 1
        return result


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


class PrefixStore:
    """Bounded LRU of prompt snapshots. Match bytes, not just a hash."""
    def __init__(self, capacity, pages):
        self.capacity = capacity
        self.entries = OrderedDict()
        self.pages = pages
        self.evictions = 0

    def match(self, tokens):
        key = max((key for key in self.entries if tokens.startswith(key)),
                  key=len, default=None)
        if key is None:
            return None
        self.entries.move_to_end(key)
        return self.entries[key]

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

    def invalidate(self, roots, *, route=None):
        """Remove cached descendants, in LRU order. Active references stay valid."""
        if type(roots) is not list:
            if not issubclass(type(roots), list):
                raise ValueError("expected a prefix list")
            roots = list.copy(roots)
        if any(
                type(k) is not bytes or not k or len(k) % 4 for k in roots):
            raise ValueError("expected a list of nonempty encoded prefixes")
        entries = self.entries
        if not entries or not roots:
            return []
        first = roots[0]
        if route is not None and route.select(len(first) > 1024) == "X":
            prefix = tuple(roots)
            removed = [key for key in entries if key.startswith(prefix)]
        else:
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

    def _make_room(self):
        if len(self.entries) >= self.capacity:
            _, old = self.entries.popitem(last=False)
            self.pages.drop(old.page)
            self.evictions += 1

    def add(self, key, states, anchor):
        self._make_room()
        page = self.pages.acquire()
        self.pages.data[page].copy_(states)
        self.entries[key] = Cursor(page, len(key)//4, anchor.clone())

    def remember(self, key, cursor):
        """Keep a reference to an admitted prompt before its first decode."""
        if key in self.entries:
            self.entries.move_to_end(key)
            return
        self._make_room()
        self.entries[key] = Cursor(self.pages.share(cursor.page), cursor.length, cursor.anchor)

    def clear(self):
        for cursor in self.entries.values():
            self.pages.drop(cursor.page)
        self.entries.clear()
