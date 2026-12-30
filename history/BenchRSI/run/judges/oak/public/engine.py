from collections import Counter, OrderedDict
from dataclasses import dataclass


@dataclass
class _Snapshot:
    tokens: tuple[int, ...]
    readers: int = 0


@dataclass
class _Request:
    tokens: tuple[int, ...]
    source: _Snapshot | None

    @property
    def matched(self):
        return len(self.source.tokens) if self.source else 0

    @property
    def cost(self):
        return len(self.tokens) - self.matched


class Pool:
    def __init__(self, slots, budget):
        self._slots = slots
        self._budget = budget
        self._used = Counter()
        self._active = {}
        self._records = OrderedDict()

    def _lookup(self, tokens):
        for size in range(len(tokens), 0, -1):
            record = self._records.get(tokens[:size])
            if record is not None:
                self._records.move_to_end(record.tokens)
                return record
        return None

    def start(self, user, name, tokens):
        key = user, name
        if key in self._active:
            raise ValueError(key)
        request = _Request(tokens, self._lookup(tokens))
        if self._used[user] + request.cost > self._budget:
            return None
        self._active[key] = request
        self._used[user] += request.cost
        if request.source:
            request.source.readers += 1
        return request.matched

    def _release(self, user, name):
        request = self._active.pop((user, name))
        self._used[user] -= request.cost
        if not self._used[user]:
            del self._used[user]
        if request.source:
            request.source.readers -= 1
        return request

    def _make_room(self):
        if len(self._records) < self._slots:
            return True
        victim = next((key for key, item in self._records.items()
                       if item.readers == 0), None)
        if victim is None:
            return False
        del self._records[victim]
        return True

    def finish(self, user, name):
        request = self._release(user, name)
        target = request.tokens
        if target not in self._records and not self._make_room():
            return
        item = request.source if request.cost == 0 else _Snapshot(target)
        self._records[target] = item
        self._records.move_to_end(target)

    def cancel(self, user, name):
        self._release(user, name)
