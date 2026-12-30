"""Tenant-scoped prefix buckets with a shared, entry-count LRU."""
from collections import OrderedDict


def _check_tenant(tenant):
    if type(tenant) is not int and type(tenant) is not str:
        raise ValueError("tenant must be a native int or str")


class _Entry:
    __slots__ = ("tenant", "key", "cursor", "page")

    def __init__(self, tenant, key, cursor):
        self.tenant = tenant
        self.key = key
        self.cursor = cursor
        self.page = cursor.page


class Store:
    def __init__(self, capacity, pages):
        self.capacity = capacity
        self.pages = pages
        self._tenants = {}  # tenant -> descending list of (length, suffix buckets)
        self._lru = OrderedDict()

    def match(self, tenant, tokens):
        _check_tenant(tenant)
        size = len(tokens)
        for length, buckets in self._tenants.get(tenant, ()):
            if length > size:
                continue
            tail = tokens[length - 16 if length >= 16 else 0:length]
            for entry in buckets.get(tail, ()):
                if tokens.startswith(entry.key):
                    self._lru.move_to_end(entry)
                    return entry.cursor
        return None

    def remember(self, tenant, key, cursor):
        _check_tenant(tenant)
        if type(key) is not bytes or not key or len(key) % 4:
            raise ValueError("key must be nonempty bytes aligned to four bytes")
        if self.capacity == 0:
            return

        levels = self._tenants.get(tenant, ())
        length, tail = len(key), key[-16:]
        pos = 0
        while pos < len(levels) and levels[pos][0] > length:
            pos += 1
        buckets = levels[pos][1] if pos < len(levels) and levels[pos][0] == length else None
        bucket = buckets.get(tail) if buckets is not None else None
        if bucket:
            for entry in bucket:
                if entry.key == key:
                    self._lru.move_to_end(entry)
                    return

        entry = _Entry(tenant, key, cursor)
        self.pages.share(entry.page)
        try:
            self._lru[entry] = None
            # Publish the local change in one final container operation.
            if bucket is not None:
                bucket.append(entry)
            elif buckets is not None:
                buckets[tail] = [entry]
            elif levels:
                levels.insert(pos, (length, {tail: [entry]}))
            else:
                self._tenants[tenant] = [(length, {tail: [entry]})]
        except BaseException:
            self._lru.pop(entry, None)
            self.pages.drop(entry.page)
            raise

        if len(self._lru) > self.capacity:
            old, _ = self._lru.popitem(last=False)
            self._evict(old)

    def _evict(self, entry):
        levels = self._tenants[entry.tenant]
        length, tail = len(entry.key), entry.key[-16:]
        for pos, (size, buckets) in enumerate(levels):
            if size == length:
                bucket = buckets[tail]
                bucket.remove(entry)
                if not bucket:
                    del buckets[tail]
                if not buckets:
                    del levels[pos]
                if not levels:
                    del self._tenants[entry.tenant]
                self.pages.drop(entry.page)
                return

    def revoke(self, tenant):
        _check_tenant(tenant)
        for _, buckets in self._tenants.pop(tenant, ()):
            for bucket in buckets.values():
                for entry in bucket:
                    del self._lru[entry]
                    self.pages.drop(entry.page)
