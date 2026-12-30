"""在当前目录用 py -3.10 -B probe.py 运行。只观察 Pool 的公开返回值及异常。"""
import sys

from engine import Pool


def step(method, *args, expected=None):
    try:
        actual = method(*args)
    except (ValueError, KeyError) as exc:
        actual = type(exc).__name__
    mark = "符合" if actual == expected else "偏差"
    print(f"  {method.__name__}{args} 预期 {expected!r}，实测 {actual!r}，{mark}")
    return actual


def publish(pool, value):
    step(pool.start, "p", "r", (value,), expected=0)
    step(pool.finish, "p", "r")


def read(pool, value, expected):
    result = step(pool.start, "q", "r", (value,), expected=expected)
    if result is not None:
        step(pool.cancel, "q", "r")
    return result


def rejection(first):
    print(f"\nR1 拒绝前缀首项为 {first}，Pool(2,1)")
    p = Pool(2, 1)
    publish(p, 1)
    publish(p, 2)
    # 两种输入都超出额度。合同要求拒绝后顺序仍是 1、2。
    step(p.start, "q", "r", (first, 3, 4))
    publish(p, 3)
    # 只读探测均以 cancel 收尾，未命中不会发布。
    return read(p, 1, 0), read(p, 2, 1)


def republish(reader_first, first_user="a", second_user="b"):
    print(f"\nR2 先结束 {first_user}，读者在第二次发布"
          f"{'前' if reader_first else '后'}借用，Pool(1,1)")
    p = Pool(1, 1)
    for user in ("a", "b"):
        step(p.start, user, "r", (7,), expected=0)
    step(p.finish, first_user, "r")
    if reader_first:
        step(p.start, "w", "r", (7,), expected=1)
    step(p.finish, second_user, "r")
    if not reader_first:
        step(p.start, "w", "r", (7,), expected=1)
    # w 仍借用唯一记录，9 应当放弃发布。
    publish(p, 9)
    result = read(p, 7, 1), read(p, 9, 0)
    step(p.cancel, "w", "r")
    # 放弃的发布不会排队。归还后新发布才可替换 7。
    read(p, 7, 1)
    publish(p, 8)
    read(p, 8, 1)
    return result


def basics():
    print("基础对照，Pool(3,2)")
    p = Pool(3, 2)
    step(p.start, "a", "r", (1, 2), expected=0)
    step(p.start, "a", "other", (3,))
    step(p.start, "a", "r", (3,), expected="ValueError")
    step(p.finish, "a", "r")
    step(p.cancel, "a", "r", expected="KeyError")
    step(p.finish, "a", "r", expected="KeyError")
    publish(p, 1)
    step(p.start, "a", "r", (1, 2, 3, 4), expected=2)
    step(p.start, "a", "s", (1, 2), expected=2)
    step(p.start, "b", "r", (1, 2, 3, 4), expected=2)
    step(p.cancel, "a", "s")
    step(p.cancel, "a", "r")
    step(p.cancel, "b", "r")
    step(p.start, "a", "r", (1, 2, 3, 4), expected=2)
    step(p.cancel, "a", "r")


if __name__ == "__main__":
    if not sys.stdout.isatty() and hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    basics()
    control = rejection(9)
    case = rejection(1)
    print("R1 按 1、2 探测，预期 (0, 1)，对照", control, "命中后被拒", case)
    control = republish(False)
    case = republish(True)
    reverse = republish(True, "b", "a")
    print("R2 按 7、9 探测，预期 (1, 0)，对照", control, "发布前借用", case, "交换发布者", reverse)
