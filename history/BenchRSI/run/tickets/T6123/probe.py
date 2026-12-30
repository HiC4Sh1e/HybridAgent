"""仅通过 Pool 的公开接口比较操作序列。"""
import sys
from engine import Pool


def publish(pool, user, name, tokens, match=0):
    assert pool.start(user, name, tokens) == match
    assert pool.finish(user, name) is None


def inspect_hits(pool, *tokens):
    result = []
    for t in tokens:
        hit = pool.start("probe", "check", t)
        result.append(hit)
        if hit is not None:
            pool.cancel("probe", "check")
    return result


def rejected_lookup(attempt):
    p = Pool(2, 1)
    for key in (1, 2):
        publish(p, "u", "seed", (key,))
    if attempt:
        refused = p.start("u", "x", (1, 3, 4))
        print("R1 超额请求返回", refused)
        assert refused is None
    publish(p, "u", "x", (3,))
    return inspect_hits(p, (1,), (2,))


def repeated_publication(finish_late):
    p = Pool(1, 1)
    assert p.start("u", "slow", (1,)) == 0
    publish(p, "v", "first", (1,))
    assert p.start("w", "reader", (1,)) == 1
    if finish_late:
        p.finish("u", "slow")
    else:
        p.cancel("u", "slow")
    publish(p, "v", "other", (2,))
    hits = inspect_hits(p, (1,), (2,))
    p.cancel("w", "reader")
    return hits


def raises(exc, operation, *args):
    try:
        operation(*args)
    except exc:
        return
    raise AssertionError(exc.__name__)


def basic_checks():
    p = Pool(2, 2)
    publish(p, "a", "seed", (0,))
    publish(p, "b", "seed", (0, 1), 1)
    assert p.start("a", "r", (0, 1, 2, 3)) == 2
    raises(ValueError, p.start, "a", "r", (9, 8, 7))
    assert p.start("a", "more", (4,)) is None
    assert p.start("b", "r", (4, 5)) == 0
    assert p.start("a", "exact", (0, 1)) == 2
    assert p.cancel("a", "exact") is None
    assert p.cancel("a", "r") is None
    raises(KeyError, p.finish, "a", "r")
    raises(KeyError, p.cancel, "a", "r")
    assert p.start("a", "r", (4, 5)) == 0
    p.cancel("a", "r")
    p.cancel("b", "r")
    print("通过：最长前缀、精确匹配、额度、请求键与异常")
    p = Pool(1, 1)
    publish(p, "u", "r", (1,))
    publish(p, "u", "r", (1, 2), 1)
    assert inspect_hits(p, (1, 2)) == [2]
    print("通过：单槽归还后发布扩展提示")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print("依次探测 (1,) 和 (2,) 的命中长度。探测成功即取消，不发布。")
    print("R1 无拒绝对照，预期 [0, 1]，实测", rejected_lookup(False))
    print("R1 插入拒绝，预期 [0, 1]，实测", rejected_lookup(True))
    print("R2 取消慢请求对照，预期 [1, 0]，实测", repeated_publication(False))
    print("R2 完成慢请求，预期 [1, 0]，实测", repeated_publication(True))
    basic_checks()
