"""在当前目录运行 py -3.10 -B probe.py。只调用 Pool 的公开接口。"""
import sys
from engine import Pool


class Trace:
    def __init__(self, label, slots, budget):
        self.pool = Pool(slots, budget)
        print(f"\n{label}  Pool({slots}, {budget})")

    def call(self, method, expected, *args):
        try:
            actual = getattr(self.pool, method)(*args)
        except (KeyError, ValueError) as err:
            actual = type(err).__name__
        mark = "符合" if actual == expected else "偏差"
        print(f"{method}{args}  预期 {expected}  实测 {actual}  {mark}")
        return actual

    def publish(self, user, tokens, expected=0):
        self.call("start", expected, user, "pub", tokens)
        self.call("finish", None, user, "pub")

    def read(self, tokens, expected):
        if self.call("start", expected, "q", "read", tokens) is not None:
            self.call("cancel", None, "q", "read")


def eviction():
    for title, tokens in [("省略中间请求", None), ("未命中且拒绝", (9, 8, 7)),
                          ("命中后拒绝", (1, 8, 7)), ("成功借用后取消", (1, 8))]:
        t = Trace("A " + title, 2, 1)
        t.publish("u", (1,))
        t.publish("u", (2,))
        success = tokens == (1, 8)
        if tokens is not None:
            t.call("start", 1 if success else None, "u", "x", tokens)
            if success:
                t.call("cancel", None, "u", "x")
        t.publish("u", (3,))
        t.read((1,), int(success))
        t.read((2,), int(not success))
        t.read((3,), 1)


def shared():
    for first, last in [("a", "b"), ("b", "a")]:
        for mode in ["第二个请求取消", "第二个请求稍后精确命中", "两个未命中都发布"]:
            t = Trace("B " + first + " 先发布 " + mode, 1, 1)
            t.call("start", 0, first, "x", (1,))
            late = mode == "第二个请求稍后精确命中"
            if not late:
                t.call("start", 0, last, "x", (1,))
            t.call("finish", None, first, "x")
            if late:
                t.call("start", 1, last, "x", (1,))
            t.call("start", 1, "c", "hold", (1,))
            t.call("cancel" if mode == "第二个请求取消" else "finish", None, last, "x")
            t.publish("d", (2,))
            t.read((1,), 1)
            t.read((2,), 0)
            t.call("cancel", None, "c", "hold")
            t.publish("d", (3,))
            t.read((3,), 1)


def controls():
    for order in [("u", "v"), ("v", "u")]:
        t = Trace("前缀与用户额度 " + str(order), 3, 2)
        t.publish("u", (1,))
        t.publish("u", (1, 2), 1)
        for user in order:
            t.call("start", 2, user, "fork", (1, 2, 3, 4))
            t.call("start", None, user, "miss", (1, 9, 3, 4))
            t.call("start", 2, user, "hit", (1, 2))
            t.call("cancel", None, user, "hit")
        for user in reversed(order):
            t.call("cancel", None, user, "fork")
        t.read((1, 2, 3, 4), 2)
        t.read((1, 9, 3, 4), None)
        t = Trace("分叉后归还 " + str(order), 1, 2)
        t.publish("u", (1,))
        t.call("start", 1, "u", "f", (1, 2))
        t.call("start", 1, "v", "f", (1, 3))
        t.call("finish", None, order[0], "f")
        t.read((1,), 1)
        t.call("finish", None, order[1], "f")
        t.read((1,), 0)
        t.read((1, 2), 2 if order[1] == "u" else 0)
        t.read((1, 3), 2 if order[1] == "v" else 0)
    t = Trace("键复用与异常优先级", 1, 1)
    t.call("start", 0, "u", "x", (5,))
    t.call("start", "ValueError", "u", "x", (9, 9))
    t.call("start", None, "u", "y", (5,))
    t.call("cancel", None, "u", "x")
    t.call("finish", "KeyError", "u", "x")
    t.call("start", 0, "u", "x", (6,))
    t.call("finish", None, "u", "x")
    t.call("cancel", "KeyError", "u", "x")
    t.read((5,), 0)
    t.read((6,), 1)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    eviction()
    shared()
    controls()
