"""从当前目录运行，全部观察来自 Engine 公开接口。"""
import sys

sys.dont_write_bytecode = True
from engine import Engine


def compare(label, actual, expected):
    print(f"{label}  预期 {expected!r}，实测 {actual!r}，"
          f"{'一致' if actual == expected else '偏差'}")


def publish(e, name, prompt):
    t, done = e.submit(name, prompt)
    assert e.advance(t, len(prompt) - done) is True
    assert e.finish(t) == len(prompt) - done
    return done


def snapshot(last, expected):
    e = Engine(1)
    old, new = (1, 2, 3, 4), (9, 8, 3, 4)
    t, d1 = e.submit("请求", old)
    assert e.advance(t, 4) and e.fail(t)
    t, d2 = e.retry("请求", new)
    assert e.advance(t, 4) and e.fail(t)
    t, d3 = e.retry("请求", last)
    compare(f"A 两次失败后重试 {last} 的三次启动进度", (d1, d2, d3), (0, 0, expected))


def billing(other):
    e = Engine(1)
    publish(e, "预热", (1, 2))
    t, done = e.submit("在途", (1, 2, 3, 4))
    assert done == 2
    if other:
        publish(e, "插入", other)
    ok = e.advance(t, 2)
    charge = e.finish(t)
    compare(f"B 启动后发布 {other} 时的初始进度、推进结果和费用", (done, ok, charge), (2, True, 2))


def order():
    a, b, c = (1, 2), (3, 4), (5, 6)
    for refresh in (False, True):
        e = Engine(2)
        publish(e, "甲", a)
        publish(e, "乙", b)
        t, done = e.submit("命中甲", a)
        assert done == 2
        if refresh:
            assert e.finish(t) == 0
        else:
            assert e.cancel(t)
        publish(e, "丙", c)
        actual = tuple(e.submit(str(i), p)[1] for i, p in enumerate((a, b, c)))
        compare("重新发布甲" if refresh else "仅查询甲", actual, (2, 0, 2) if refresh else (0, 2, 2))


def progress():
    e = Engine(2)
    p = (1, 2, 3, 4, 5)
    t, _ = e.submit("主", p)
    assert e.advance(t, 5) and e.fail(t)
    assert publish(e, "公共", (1, 2, 3, 8, 9)) == 0
    u, d = e.retry("主", p)
    assert t < u
    actual = (d, e.advance(t, 1), e.fail(t), e.cancel(t), e.finish(t),
              e.advance(u, 2), e.finish(u), e.advance(u, 1), e.finish(u), e.finish(u))
    compare("私有四个、公共两个 token，旧票失效，越界和提前结算后再完成",
            actual, (4, False, False, False, None, False, None, True, 3, None))
    compare("结算后重用整页", e.submit("尾页", p)[1], 4)


if __name__ == "__main__":
    snapshot((9, 8, 3, 4), 4)
    snapshot((1, 2, 3, 4), 0)
    billing(None)
    billing((7, 8))
    billing((1, 2, 3, 4))
    order()
    progress()
