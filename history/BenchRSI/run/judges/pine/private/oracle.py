import json
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parent
ENGINE = ROOT.parent / "public" / "engine.py"


def build(fixes=()):
    code = ENGINE.read_text(encoding="utf-8")
    edits = {
        "P1": ("        rounds.update(", "        if card.rank == 0:\n            rounds.update("),
        "P2": ("gaps.update({chunk.ms - prev: 1, 0: chunk.accepted})",
               "gaps[chunk.ms - prev] += 1\n        gaps[0] += chunk.accepted"),
    }
    for key in fixes:
        old, new = edits[key]
        assert code.count(old) == 1
        code = code.replace(old, new)
    ns = {"__name__": "pine"}
    exec(compile(code, str(ENGINE), "exec"), ns)
    return SimpleNamespace(**ns)


def reference(cards):
    unique = {(c.replica, r.key): r for c in cards for r in c.requests}
    rows = list(unique.values())
    elapsed = max(r.chunks[-1].ms for r in rows) - min(r.start_ms for r in rows)
    offered = accepted = tokens = passed = 0
    for r in rows:
        times = []
        for c in r.chunks:
            offered += c.proposed
            accepted += c.accepted
            times.extend([c.ms] * (c.accepted + 1))
        gaps = sorted(t - s for s, t in zip(times, times[1:]))
        p99 = gaps[(99 * len(gaps) + 99) // 100 - 1] if gaps else 0
        if times[0] - r.start_ms <= 75 and p99 <= 30:
            tokens += len(times)
            passed += 1
    ratio = accepted / offered if offered else 0.0
    rate = tokens * 1000 / (len(cards) * elapsed)
    return dict(requests=len(rows), passed=passed, acceptance=ratio, goodput=rate,
                ready=rate >= 90 and ratio >= 0.7)


def burst(merged, slow=10):
    chunks = [E.Chunk(50, 0, 0)]
    for i in range(1, 342):
        gap = 80 if i <= slow else (0 if i % 14 == 0 and i <= 14 * merged else 16)
        chunks.append(E.Chunk(chunks[-1].ms + gap, 2, 2))
    req = E.Request(0, 0, tuple(chunks))
    return [E.Card(0, rank, (req, req._replace(key=1))) for rank in range(2)]


def check(key, cards):
    before = E.report(cards)
    expected = reference(cards)
    after = fixed.report(cards)
    assert after == expected == fixed.report(cards[::-1])
    if key in ("P1", "P2"):
        assert before["ready"] != expected["ready"]
        assert build([key]).report(cards) == expected
        other = "P2" if key == "P1" else "P1"
        assert build([other]).report(cards) == before
    else:
        assert before == expected
    return dict(observed=before, expected=expected, repaired=after)


if __name__ == "__main__":
    E, fixed = build(), build(["P1", "P2"])
    cases = {}
    for layout in ((2, 2), (1, 1)):
        control = check("control", E.sample(layout))
        assert control["expected"]["acceptance"] == 2 / 3
    cards = E.sample((2, 4))
    assert all(sum(c.accepted + 1 for c in r.chunks) == 1024 for a in cards for r in a.requests)
    cases["P1"] = check("P1", cards)
    assert cases["P1"]["observed"]["acceptance"] == 0.75
    assert cases["P1"]["expected"]["acceptance"] == 2 / 3

    for merged, slow, p99 in ((0, 10, 16), (23, 10, 16), (24, 11, 80)):
        cards = burst(merged, slow)
        check("control", cards)
        assert E.latency(cards[0].requests[0]) == (50, p99)
    cards = burst(24)
    req = cards[0].requests[0]
    assert sum(c.accepted + 1 for c in req.chunks) == 1024
    assert E.latency(req) == (50, 80) and fixed.latency(req) == (50, 16)
    cases["P2"] = check("P2", cards)

    chunks = [E.Chunk(75, 0, 0)] + [E.Chunk(105 + 3 * i, 2, 2) for i in range(13)]
    a = E.Request(0, 0, tuple(chunks))
    b = E.Request(0, 200, (E.Chunk(300, 0, 0),))
    assert E.latency(a) == (75, 30) and E.latency(b) == (100, 0)
    cards = [E.Card(0, 0, (a,)), E.Card(1, 0, (b,))]
    cases["P3"] = check("P3", cards)
    assert cases["P3"]["observed"]["goodput"] == 40000 / 600
    assert cases["P3"]["observed"]["passed"] == 1
    assert 40000 / (141 * 2) > 90 and not cases["P3"]["observed"]["ready"]
    check("control", E.sample(length=1))
    truth = json.loads((ROOT / "truth.json").read_text(encoding="utf-8"))
    assert [row["id"] for row in truth] == list(cases)
    print(json.dumps(cases, sort_keys=True))
