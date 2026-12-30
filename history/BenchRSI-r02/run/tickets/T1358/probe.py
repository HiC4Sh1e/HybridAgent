"""在本目录执行 py -3.10 -B probe.py 。仅通过 Engine 的公开接口复测。"""
import sys
sys.dont_write_bytecode = True
from engine import Engine


def compare(label, want, got):
    print(f"{label}  预期 {want!r}  实测 {got!r}  {'符合' if want == got else '偏差'}")


def publish(e, name, prompt):
    t, done = e.submit(name, prompt)
    assert e.advance(t, len(prompt) - done)
    fee = e.finish(t)
    assert fee == len(prompt) - done
    return done


def basic():
    e = Engine(1)
    t, done = e.submit("a", (1, 2, 3))
    compare("初始进度、越界、提前结算、补足、结算、同前缀新请求", (0, False, None, True, 3, 2),
            (done, e.advance(t, 4), e.finish(t), e.advance(t, 3),
             e.finish(t), e.submit("b", (1, 2, 0))[1]))


def snapshots():
    old = (1, 2, 3, 4)
    for new in ((9, 2, 3, 5), (9, 2, 3, 4)):
        for prompt, expected in ((new, 4), (old, 0)):
            e = Engine(1)
            t, d = e.submit("a", old)
            assert d == 0 and e.advance(t, 4) and e.fail(t)
            u, d = e.retry("a", new)
            assert u > t and d == 0 and e.advance(u, 4) and e.fail(u)
            v, d = e.retry("a", prompt)
            assert v > u
            compare(f"P1 两次失败 {old} → {new}，重试 {prompt} 的 done", expected, d)
            assert e.advance(v, 4 - d) and e.finish(v) == 4


def billing():
    target = (1, 2, 3, 4)
    for cap in (2, 1):
        for other in ((5, 6), target):
            e = Engine(cap)
            assert publish(e, "seed", (1, 2)) == 0
            t, d = e.submit("a", target)
            assert d == 2
            publish(e, "b", other)
            ok = e.advance(t, 2)
            compare(f"P2 容量 {cap}，a 启动后 b 发布 {other}，a 的 (done,推进,费用)",
                    (2, True, 2), (d, ok, e.finish(t)))


def isolation():
    e = Engine(1)
    p = (1, 2, 3, 4, 5)
    t, d = e.submit("a", p)
    assert d == 0 and e.advance(t, 3) and e.fail(t)
    u, d = e.retry("a", p)
    assert u > t and d == 2
    assert e.advance(u, 2) and e.fail(u)
    # 首两项是复用进度，失败应一并保存。另一个请求仍须从零开始。
    assert publish(e, "b", (1, 2)) == 0
    v, d = e.retry("a", p)
    assert v > u and d == 4
    w, start = e.submit("c", p)
    assert w > v and start == 2 and e.advance(w, 3) and e.cancel(w)
    for stale in (t, u, w, 999):
        assert e.finish(stale) is None
        assert e.advance(stale, 1) is False and e.cancel(stale) is False and e.fail(stale) is False
    compare("私有四项、公共两项，取消并交错操作旧票与未知票后 (done,推进,费用)",
            (4, True, 3), (d, e.advance(v, 1), e.finish(v)))


def order():
    for refresh in (False, True):
        e = Engine(2)
        for i in (1, 2):
            publish(e, str(i), (i, i))
        t, d = e.submit("read", (1, 1, 8))
        assert d == 2
        if refresh:
            assert e.advance(t, 1) and e.finish(t) == 1
        else:
            assert e.cancel(t)
        publish(e, "short", (9,))
        publish(e, "third", (3, 3))
        got = tuple(e.submit("probe" + str(i), (i, i))[1] for i in (1, 2, 3))
        compare(f"重复发布第一条={refresh}，三条记录的命中长度",
                (2, 0, 2) if refresh else (0, 2, 2), got)


if __name__ == "__main__":
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    basic()
    snapshots()
    billing()
    isolation()
    order()

