"""运行 py -3.10 -B probe.py。仅通过 Engine 公共方法观测。"""
import sys
from engine import Engine


class Trial:
    def __init__(self, title, capacity=1):
        self.engine = Engine(capacity)
        self.sequence = 0
        print(f"\n{title}   容量={capacity}")

    def step(self, expected, method, *args):
        got = getattr(self.engine, method)(*args)
        ok = type(got) is type(expected) and got == expected
        print(f"  {method}{args} -> {got!r}  合同={expected!r}  {'符合' if ok else '偏差'}")
        if method in ("submit", "retry"):
            self.sequence += 1
        return got

    def publish(self, name, prompt, public=0):
        ticket = self.sequence + 1
        self.step((ticket, public), "submit", name, prompt)
        self.step(True, "advance", ticket, len(prompt) - public)
        self.step(len(prompt) - public, "finish", ticket)


def retry_case(second, replay, expected):
    t = Trial("C1 两次失败后读取新快照")
    t.step((1, 0), "submit", "R", (1, 2, 3, 4))
    t.step(True, "advance", 1, 4)
    t.step(True, "fail", 1)
    t.step((2, 0), "retry", "R", second)
    t.step(True, "advance", 2, 4)
    t.step(True, "fail", 2)
    _, done = t.step((3, expected), "retry", "R", replay)
    if done != expected:
        t.step(4 if expected == 4 else None, "finish", 3)
        return
    if done < 4:
        t.step(True, "advance", 3, 4 - done)
    t.step(4, "finish", 3)
    t.step((4, 4), "submit", "next", replay)
    t.step(True, "cancel", 4)


def charge_case(seed, other, capacity):
    t = Trial("C2 在两个请求的结算之间观测费用", capacity)
    target = (1, 2, 3, 4)
    t.publish("seed", seed)
    t.step((2, len(seed)), "submit", "held", target)
    t.step(True, "advance", 2, len(target) - len(seed))
    t.publish("other", other, 2 if other[:2] == seed[:2] else 0)
    t.step(4 - len(seed), "finish", 2)
    t.step(None, "finish", 2)
    t.step((4, 4), "submit", "next", target)
    t.step(0, "finish", 4)


def lifecycle():
    t = Trial("对照 进度、旧票、快照替换与取消")
    p = (1, 2, 3, 4, 5)
    t.step((1, 0), "submit", "r", p)
    t.step(False, "advance", 1, 6)
    t.step(None, "finish", 1)
    t.step(True, "advance", 1, 5)
    t.step(True, "fail", 1)
    t.step((2, 4), "retry", "r", p)
    for ticket in (1, 99):
        t.step(False, "advance", ticket, 1)
        t.step(False, "fail", ticket)
        t.step(False, "cancel", ticket)
        t.step(None, "finish", ticket)
    t.step(True, "fail", 2)
    t.step((3, 2), "retry", "r", (1, 2, 3, 9))
    t.step(True, "fail", 3)
    t.step((4, 2), "retry", "r", p)
    t.step(True, "cancel", 4)
    t.step(False, "cancel", 4)
    t.step((5, 0), "submit", "next", p)
    t.step(True, "cancel", 5)


def order_case(refresh):
    t = Trial("对照 重发刷新" if refresh else "对照 查询不刷新", 2)
    a, b, c = (1, 2), (3, 4), (5, 6)
    t.publish("a", a)
    t.publish("b", b)
    t.step((3, 2), "submit", "read", a)
    if refresh:
        t.step(0, "finish", 3)
    else:
        t.step(True, "cancel", 3)
    t.publish("c", c)
    t.step((5, 2 if refresh else 0), "submit", "check-a", a)
    t.step((6, 0 if refresh else 2), "submit", "check-b", b)


def private_case():
    t = Trial("对照 公共两枚、私有四枚，最终以公共抵扣")
    p = (1, 2, 3, 4, 5)
    t.step((1, 0), "submit", "r", p)
    t.step(True, "advance", 1, 4)
    t.step(True, "fail", 1)
    t.publish("pub", (1, 2, 9))
    t.step((3, 4), "retry", "r", p)
    t.step(True, "advance", 3, 1)
    t.step(3, "finish", 3)


if __name__ == "__main__":
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    lifecycle()
    new = (9, 2, 3, 4)
    other = (9, 2, 3, 5)
    retry_case(new, new, 4)
    retry_case(new, (1, 2, 3, 4), 0)
    retry_case(other, other, 4)
    for size in (1, 2):
        charge_case((1, 2, 3, 4), (7, 8), size)
        charge_case((1, 2), (1, 2, 3, 4), size)
    order_case(False)
    order_case(True)
    private_case()


