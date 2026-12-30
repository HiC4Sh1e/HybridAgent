from collections import OrderedDict


def _check_tenant(tenant):
    if type(tenant) is not int and type(tenant) is not str:
        raise ValueError("expected an int or str tenant")


def _size(key):
    if type(key) is not bytes or not key or len(key) % 4:
        raise ValueError("expected nonempty, token-aligned bytes")
    return len(key)


class _Entry:
    __slots__ = ("tenant", "first", "key", "size", "cursor", "page")

    def __init__(self, tenant, first, key, cursor):
        self.tenant = tenant
        self.first = first
        self.key = key
        self.size = len(key)
        self.cursor = cursor
        self.page = cursor.page


class Store:
    """Each entry owns one page reference. Matches borrow the original snapshot."""

    def __init__(self, capacity, pages):
        self.capacity = capacity
        self.pages = pages
        self._tenants = {}
        self._lru = OrderedDict()

    def match(self, tenant, tokens):
        _check_tenant(tenant)
        size = _size(tokens)
        buckets = self._tenants.get(tenant)
        if buckets is None:
            return None
        for entry in buckets.get(tokens[:4], ()):
            if entry.size > size:
                continue
            if tokens is entry.key or tokens.startswith(entry.key):
                self._lru.move_to_end(entry)
                return entry.cursor
        return None

    def remember(self, tenant, key, cursor):
        _check_tenant(tenant)
        size = _size(key)
        if not self.capacity:
            return

        first = key[:4]
        buckets = self._tenants.get(tenant, {})
        bucket = buckets.get(first, [])
        for pos, old in enumerate(bucket):
            if old.size < size:
                break
            if old.size == size and old.key == key:
                self._lru.move_to_end(old)
                return
        else:
            pos = len(bucket)

        entry = _Entry(tenant, first, key, cursor)
        self.pages.share(entry.page)
        try:
            bucket.insert(pos, entry)
            buckets[first] = bucket
            self._tenants[tenant] = buckets
            self._lru[entry] = None
        except BaseException:
            self._lru.pop(entry, None)
            if pos < len(bucket) and bucket[pos] is entry:
                del bucket[pos]
            if not bucket:
                buckets.pop(first, None)
            if not buckets:
                self._tenants.pop(tenant, None)
            self.pages.drop(entry.page)
            raise

        if len(self._lru) > self.capacity:
            victim, _ = self._lru.popitem(last=False)
            buckets = self._tenants[victim.tenant]
            bucket = buckets[victim.first]
            bucket.remove(victim)
            if not bucket:
                del buckets[victim.first]
            if not buckets:
                del self._tenants[victim.tenant]
            self.pages.drop(victim.page)

    def revoke(self, tenant):
        _check_tenant(tenant)
        buckets = self._tenants.pop(tenant, None)
        if buckets is not None:
            for bucket in buckets.values():
                for entry in bucket:
                    del self._lru[entry]
                    self.pages.drop(entry.page)
