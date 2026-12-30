"""Exercise the public implementation and a local repair on the same inputs."""

import json
from itertools import permutations, product
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "public"))
from engine import Engine, Exchange


class OrderedExchange(Exchange):
    def signature(self):
        return self.ring, self.width


class RepairedEngine(Engine):
    def _execute(self, op):
        return super()._execute(OrderedExchange(op.ring, op.inputs))

    def _fits(self, wave):
        for d, limit in self._limits.items():
            peaks = [max((op.width for op in lane if d in op.ring), default=0)
                     for lane in wave]
            if sum(peaks) > limit:
                return False
        return True


def exchange(ring, rows, seed=0):
    return Exchange(ring, {d: tuple(10**d + seed + i for i in range(rows))
                           for d in ring})


def direct(op):
    result = {}
    for src, dst in zip(op.ring, op.ring[1:] + op.ring[:1]):
        result[dst] = tuple(x + y for x, y in zip(op.inputs[src], op.inputs[dst]))
    return result


def enumerate_peak(wave, d):
    # For one device, choose an active step independently in each queue.
    def slots(op):
        if d not in op.ring:
            return 0
        n = len(op.inputs[d])
        width = 1
        while width < n:
            width *= 2
        return width
    return max(sum(map(slots, active)) for active in product(*wave))


def replay_pair(cls, warm, test):
    engine = cls({0: 4, 1: 4, 2: 4})
    assert engine.run(((warm,),)) == ((direct(warm),),)
    return engine.run(((test,),))[0][0]


def check_routing():
    warm = exchange((0, 1, 2), 1)
    test = exchange((0, 2, 1), 1)
    expected = direct(test)
    observed = replay_pair(Engine, warm, test)
    fixed = replay_pair(RepairedEngine, warm, test)
    assert observed == {0: (101,), 1: (11,), 2: (110,)}
    assert expected == fixed == {0: (11,), 1: (110,), 2: (101,)}
    assert Engine({0: 1, 1: 1, 2: 1}).run(((test,),)) == ((expected,),)
    assert replay_pair(Engine, exchange(warm.ring, 2), test) == expected
    return dict(expected=expected, observed=observed, repaired=fixed)


def two_queues(a, b, c, d):
    return ((exchange((0, 1), a), exchange((0, 1), b)),
            (exchange((1, 2), c), exchange((1, 2), d)))


def check_admission():
    wave = two_queues(3, 1, 1, 3)
    limits = {0: 4, 1: 5, 2: 4}
    peaks = {d: enumerate_peak(wave, d) for d in limits}
    assert peaks == {0: 4, 1: 8, 2: 4}
    observed = Engine(limits).run(wave)
    repaired = RepairedEngine(limits).run(wave)
    assert observed is not None and repaired is None
    aligned = two_queues(3, 1, 3, 1)
    for cls in (Engine, RepairedEngine):
        assert cls(limits).run(aligned) is None
        assert cls(peaks).run(wave) == tuple(tuple(map(direct, q)) for q in wave)
    for shape in product((1, 2, 3), repeat=4):
        probe = two_queues(*shape)
        peak = enumerate_peak(probe, 1)
        for capacity in range(1, 9):
            ok = RepairedEngine({0: 4, 1: capacity, 2: 4}).run(probe) is not None
            assert ok == (capacity >= peak)
    return dict(expected_admit=False, observed_admit=observed is not None,
                repaired_admit=repaired is not None, peak=peaks, limits=limits)


def check_rotation():
    warm = exchange((0, 1, 2), 4)
    test = exchange((1, 2, 0), 3, 7)
    observed = replay_pair(Engine, warm, test)
    expected = direct(test)
    fixed = replay_pair(RepairedEngine, warm, test)
    assert expected == observed == fixed
    assert expected[0] == (115, 117, 119)
    for ring in permutations(warm.ring):
        for n, m in product((3, 4), repeat=2):
            before = exchange(ring, n)
            for k in range(3):
                after = exchange(ring[k:] + ring[:k], m, 7)
                assert replay_pair(Engine, before, after) == direct(after)
            for target in permutations(ring):
                after = exchange(target, m, 7)
                assert replay_pair(RepairedEngine, before, after) == direct(after)
    return dict(expected=expected, observed=observed, repaired=fixed)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    report = {"E1": check_routing(), "E2": check_admission(), "E3": check_rotation()}
    print(json.dumps(report, sort_keys=True))
