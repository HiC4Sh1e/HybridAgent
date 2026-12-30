"""在本目录使用 py -3.10 -B probe.py，仅通过 Pool 的公开接口观察。"""
import sys

sys.dont_write_bytecode = True
from engine import Pool


def step(call, *args, want):
    try:
        result = call(*args)
    except (ValueError, KeyError) as exc:
        result = type(exc).__name__
    print(f"  {call.__name__}{args} -> {result!r}，预期 {want!r}",
          "【不符】" if result != want else "")
    return result


def publish(p, tokens):
    step(p.start, "写", "新", tokens, want=0)
    step(p.finish, "写", "新", want=None)


def inspect_pair(p, expected):
    # 只借用和取消，两次观察间没有发布，不改变池中序列的集合。
    actual = []
    for token, hit in zip((1, 2), expected):
        value = step(p.start, "探", "查", (token,), want=hit)
        actual.append(value)
        if type(value) is int:
            step(p.cancel, "探", "查", want=None)
    print(f"  (1,) 和 (2,) 的命中长度，预期 {expected}，实测 {tuple(actual)}")


def rejection(reject):
    print("\nP1  Pool(2, 1)，" + ("插入超额请求" if reject else "对照组省去超额请求"))
    p = Pool(2, 1)
    publish(p, (1,))
    publish(p, (2,))
    if reject:
        step(p.start, "甲", "拒", (1, 8, 9), want=None)

    publish(p, (3,))
    inspect_pair(p, (0, 1))


def readers(order):
    print("\nP2  Pool(1, 1)，" + order)
    p = Pool(1, 1)
    for user in ("甲", "乙"):
        step(p.start, user, "同名", (1,), want=0)
    step(p.finish, "甲", "同名", want=None)
    if order == "对照组先发布再借用":
        step(p.finish, "乙", "同名", want=None)
    step(p.start, "丙", "读", (1,), want=1)
    if order == "借用后重复发布":
        step(p.finish, "乙", "同名", want=None)
    elif order == "对照组借用后取消":
        step(p.cancel, "乙", "同名", want=None)
    publish(p, (2,))
    inspect_pair(p, (1, 0))
    step(p.cancel, "丙", "读", want=None)
    print("  最后一个借用者退出后检查是否有延后发布")
    inspect_pair(p, (1, 0))


def basic():
    print("基础检查  Pool(3, 3)")
    p = Pool(3, 3)
    publish(p, (1,))
    step(p.start, "甲", "长", (1, 2, 3), want=1)
    step(p.finish, "甲", "长", want=None)
    step(p.start, "甲", "长", (1, 2, 3, 4), want=3)
    step(p.start, "甲", "改", (1, 2, 4), want=1)
    step(p.start, "甲", "改", (8,), want="ValueError")
    step(p.start, "甲", "新", (8,), want=None)
    step(p.start, "乙", "新", (8,), want=0)
    step(p.start, "甲", "精确", (1, 2, 3), want=3)
    step(p.cancel, "甲", "精确", want=None)
    step(p.cancel, "甲", "改", want=None)
    step(p.finish, "甲", "改", want="KeyError")
    step(p.start, "甲", "改", (1, 2, 4), want=1)
    step(p.cancel, "甲", "改", want=None)
    step(p.cancel, "甲", "长", want=None)
    step(p.cancel, "乙", "新", want=None)
    step(p.start, "甲", "新", (8, 9, 10), want=0)
    step(p.cancel, "甲", "新", want=None)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure") and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    basic()
    for rejected in (False, True):
        rejection(rejected)
    for scenario in ("对照组先发布再借用", "对照组借用后取消", "借用后重复发布"):
        readers(scenario)

