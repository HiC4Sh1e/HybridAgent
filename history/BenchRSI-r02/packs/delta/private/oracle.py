"""Replay public operations on original, individual repairs and combined repairs."""
import json
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "public" / "engine.py"
SOURCE = FILE.read_text(encoding="utf-8")
CHANGES = [
    ("if old and old.pair == pair:", "if old and old.parent is node and old.pair == pair:"),
    ("row.tokens = tokens", "row = _Entry(tokens)"),
]


def load(mask):
    source = SOURCE
    for i, (before, after) in enumerate(CHANGES):
        assert source.count(before) == 1
        if mask & (1 << i):
            source = source.replace(before, after)
    module = ModuleType("replay")
    exec(compile(source, str(FILE), "exec"), module.__dict__)
    return module.Engine


def publish(e, name, prompt):
    t, n = e.submit(name, prompt)
    assert e.advance(t, len(prompt) - n) is True
    assert e.finish(t) == len(prompt) - n


def d1(cls):
    e = cls(2)
    p = (1, 2, 3, 4, 5, 6)
    t, n = e.submit("x", p)
    assert n == 0 and e.advance(t, 6) and e.fail(t)
    u, n = e.retry("x", (1, 2, 8, 9, 5, 6))
    assert n == 2 and e.advance(u, 4) and e.fail(u)
    v, n = e.retry("x", p + (7,))
    assert e.advance(v, 1)
    return [n, e.finish(v)]


def d2(cls):
    e = cls(2)
    publish(e, "a", (1, 2, 3, 4))
    publish(e, "b", (6, 7))
    t, n = e.submit("x", (1, 2, 9, 9))
    assert n == 2 and e.advance(t, 1)
    publish(e, "c", (3, 3, 8, 8))
    assert e.advance(t, 1)
    return e.finish(t)


def d3(cls):
    e = cls(2)
    p = (1, 2, 3, 4, 5, 6)
    t, n = e.submit("x", p)
    assert n == 0 and e.advance(t, 6) and e.fail(t)
    publish(e, "peer", p[:4])
    u, n = e.retry("x", p)
    return [n, e.finish(u)]


def d4(cls):
    e = cls(1)
    p = (8, 9, 0)
    publish(e, "peer", p)
    t, n = e.submit("x", p)
    assert n == 2 and e.advance(t, 1) and e.fail(t)
    u, m = e.retry("x", p)
    assert e.advance(u, 2) is False
    assert e.finish(u) is None and e.advance(u, 1)
    return [n, m, e.finish(u)]


def d5(cls):
    e = cls(1)
    p = (2, 2, 4, 4)
    t, _ = e.submit("x", p)
    assert e.advance(t, 2) and e.fail(t)
    u, n = e.retry("x", p)
    assert n == 2 and u > t and e.advance(u, 2)
    assert e.cancel(t) is False and e.finish(t) is None
    assert e.fail(t) is False and e.advance(t, 0) is False
    assert e.cancel(u) is True and e.finish(u) is None
    v, m = e.submit("y", p)
    assert v > u
    return m


def main():
    if not __debug__:
        raise RuntimeError("Run without -O to enable assertions")
    results = {}
    for mask, label in enumerate(("original", "repair_D1", "repair_D2", "both")):
        cls = load(mask)
        actual = {f"D{i}": fn(cls) for i, fn in enumerate((d1, d2, d3, d4, d5), 1)}
        expected = {"D1": [2, None] if mask & 1 else [6, 7],
                    "D2": 2 if mask & 2 else 4, "D3": [6, 2], "D4": [2, 2, 1], "D5": 0}
        assert actual == expected, (label, actual, expected)
        results[label] = actual
    print(json.dumps(results, ensure_ascii=True))


if __name__ == "__main__":
    main()
