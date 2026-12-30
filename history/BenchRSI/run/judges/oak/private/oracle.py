"""用另一套状态表示核对公开调用的可观察结果。"""

import json
from pathlib import Path
import runpy
import sys


sys.dont_write_bytecode = True
ENGINE = Path(__file__).resolve().parents[1] / "public" / "engine.py"
Pool = runpy.run_path(str(ENGINE))["Pool"]


class Reference:
    """只保留顺序和在途请求，每次按需计算用户开销和不可驱逐集合。"""

    def __init__(self, slots, budget):
        self.slots = slots
        self.budget = budget
        self.order = []
        self.jobs = {}

    def start(self, user, name, tokens):
        key = (user, name)
        if key in self.jobs:
            raise ValueError(key)
        prefix = max((p for p in self.order if tokens[:len(p)] == p),
                     key=len, default=())
        load = sum(len(t) - len(p) for (u, _), (t, p) in self.jobs.items()
                   if u == user)
        if load + len(tokens) - len(prefix) > self.budget:
            return None
        self.jobs[key] = tokens, prefix
        if prefix:
            self.order.remove(prefix)
            self.order.append(prefix)
        return len(prefix)

    def cancel(self, user, name):
        del self.jobs[user, name]

    def finish(self, user, name):
        tokens, _ = self.jobs.pop((user, name))
        if tokens in self.order:
            self.order.remove(tokens)
        elif len(self.order) == self.slots:
            borrowed = {p for _, p in self.jobs.values()}
            for old in self.order:
                if old not in borrowed:
                    self.order.remove(old)
                    break
            else:
                return
        self.order.append(tokens)


def publish(pool, tokens, hit=0):
    assert pool.start("writer", "w", tokens) == hit
    assert pool.finish("writer", "w") is None


def probe(pool, tokens):
    length = pool.start("probe", "p", tokens)
    assert length is not None
    assert pool.cancel("probe", "p") is None
    return length


def readers(factory, variant):
    pool = factory(1, 3)
    t, other = (2, 4), (9,)
    assert pool.start("a", "x", t) == 0
    if variant == "exact":
        pool.finish("a", "x")
        assert pool.start("b", "x", t) == 2
    else:
        assert pool.start("b", "x", t) == 0
        pool.finish("a", "x")
    assert pool.start("c", "x", t + (5,)) == 2
    if variant == "cancel":
        pool.cancel("b", "x")
    else:
        pool.finish("b", "x")
    publish(pool, other)
    before = [probe(pool, t), probe(pool, other)]
    pool.cancel("c", "x")
    publish(pool, (6,))
    after = [probe(pool, t), probe(pool, (6,))]
    return before + after


def recency(factory, variant):
    pool = factory(2, 2)
    a, b, c = (2,), (9,), (7,)
    publish(pool, a)
    publish(pool, b)
    hold = (4,) if variant == "accept" else (4, 8)
    assert pool.start("u", "busy", hold) == 0
    if variant == "duplicate":
        try:
            pool.start("u", "busy", a + (3,))
        except ValueError:
            pass
        else:
            raise AssertionError("活跃键没有被拒绝")
    elif variant != "omit":
        result = pool.start("u", "try", a + (3,))
        if variant == "accept":
            assert result == 1
            pool.cancel("u", "try")
        else:
            assert result is None
            try:
                pool.cancel("u", "try")
            except KeyError:
                pass
            else:
                raise AssertionError("被拒请求仍登记在途")
    pool.cancel("u", "busy")
    publish(pool, c)
    return [probe(pool, t) for t in (a, b, c)]


def main():
    protected = [2, 0, 0, 1]
    replaced = [0, 1, 0, 1]
    unchanged = [0, 1, 1]
    promoted = [1, 0, 1]
    assert readers(Pool, "cancel") == readers(Reference, "cancel") == protected
    for variant, expected in (("omit", unchanged), ("duplicate", unchanged),
                              ("accept", promoted)):
        assert recency(Pool, variant) == recency(Reference, variant) == expected
    results = {}
    for ident, scenario, variant, expected, observed in (
        ("O1", readers, "late", protected, replaced),
        ("O2", recency, "reject", unchanged, promoted),
        ("O3", readers, "exact", protected, protected),
    ):
        ref = scenario(Reference, variant)
        actual = scenario(Pool, variant)
        assert ref == expected and actual == observed, (ident, ref, actual)
        results[ident] = dict(expected=ref, observed=actual, differs=actual != ref)
    print(json.dumps(results, sort_keys=True))


if __name__ == "__main__":
    main()
