"""在当前目录运行 py -3.10 -B probe.py。手算合同预期，仅调用 Engine 公开接口。"""
import sys
from engine import Engine


def check(label, expected, actual):
    ok = actual == expected and type(actual) is type(expected)
    print(f"{'通过' if ok else '失败'} | {label} | 预期 {expected!r} | 实际 {actual!r}")


def publish(e, name, prompt, reused=0):
    t, d = e.submit(name, prompt)
    check(f"发布 {name} {prompt}，启动复用", reused, d)
    check("补齐剩余 token", True, e.advance(t, len(prompt) - d))
    check("新请求结算时只扣公共命中", len(prompt) - reused, e.finish(t))


def rejected():
    print("\n进度、结算与失效票号")
    e = Engine(1)
    t, d = e.submit("a", (1, 2, 3))
    check("空库启动", 0, d)
    check("推进零个", True, e.advance(t, 0))
    check("拒绝越界", False, e.advance(t, 4))
    check("拒绝提前结算", None, e.finish(t))
    check("拒绝未改变进度，仍能推进三个", True, e.advance(t, 3))
    check("成功结算", 3, e.finish(t))
    b, d = e.submit("b", (1, 2, 9))
    check("末尾不同仅复用首个整页", 2, d)
    check("取消", True, e.cancel(b))
    c, _ = e.submit("c", (6, 7))
    check("失败结束本次尝试", True, e.fail(c))
    r, _ = e.retry("c", (6, 7))
    check("票号全局递增", True, t < b < c < r)
    for old in (t, b, c, r + 100):
        check(f"失效或未知票 {old} 的推进、失败、取消、结算",
              (False, False, False, None),
              (e.advance(old, 1), e.fail(old), e.cancel(old), e.finish(old)))
    check("新票仍可推进", True, e.advance(r, 2))
    check("新票正常结算", 2, e.finish(r))


def changed(first, second):
    print(f"\nS1 私有快照替换 {first} -> {second}")
    for query, expected in ((second, 4), (first, 0)):
        e = Engine(1)
        t, d = e.submit("x", first)
        check("初次冷启动", 0, d)
        check("初次完成并失败", (True, True), (e.advance(t, 4), e.fail(t)))
        u, d = e.retry("x", second)
        check("首 token 改变，必须重算", 0, d)
        check("再次完成并失败", (True, True), (e.advance(u, 4), e.fail(u)))
        v, d = e.retry("x", query)
        check(f"S1 最新快照应为 {second}，重试 {query} 的 done", expected, d)


def billing(capacity, replacement, early):
    print(f"\nC1 容量 {capacity}，插入 {replacement}，先于目标结算 {early}")
    e = Engine(capacity)
    publish(e, "seed", (1, 2))
    t, d = e.submit("target", (1, 2, 3, 4))
    check("目标启动公共命中两个 token", 2, d)
    if early:
        publish(e, "other", replacement, 2 if replacement[:2] == (1, 2) else 0)
    check("交错后目标仍需两个 token", None, e.finish(t))
    check("目标补齐两个 token", True, e.advance(t, 2))
    check("C1 按启动公共命中计费 4 - 2", 2, e.finish(t))
    if not early:
        publish(e, "other", replacement)


def shelf():
    print("\n公共缓存的分页、最长前缀及发布顺序")
    for refresh in (False, True):
        e = Engine(2)
        publish(e, "A", (1, 2, 3, 4, 5))
        publish(e, "B", (1, 2, 8, 9), 2)
        for name, prompt, expected in (
            ("长", (1, 2, 3, 4, 5, 6), 4),
            ("奇", (1, 2, 3, 7), 2),
            ("短", (1, 9, 8, 9), 0),
        ):
            t, d = e.submit(name, prompt)
            check(f"{prompt} 从所有记录取最长连续整页", expected, d)
            check("仅查询后取消", True, e.cancel(t))
        publish(e, "单", (5,))
        t, d = e.submit("查B", (1, 2, 8, 9))
        check("单 token 发布未挤走 B", 4, d)
        e.cancel(t)
        t, d = e.submit("查A", (1, 2, 3, 4))
        check("单 token 发布未挤走 A", 4, d)
        e.cancel(t)
        if refresh:
            publish(e, "更新A", (1, 2, 3, 4, 0), 4)
        publish(e, "C", (7, 8))
        check(f"查询不刷新发布时间，重复发布 A={refresh}，检查 A、B 的命中",
              (4, 2) if refresh else (2, 4),
              (e.submit("a", (1, 2, 3, 4))[1], e.submit("b", (1, 2, 8, 9))[1]))


def privacy():
    print("\n公私复用与失败、取消隔离")
    e = Engine(1)
    p = (1, 2, 3, 4, 5, 6)
    a, _ = e.submit("a", p)
    check("五个 token 后失败", (True, True), (e.advance(a, 5), e.fail(a)))
    b, d = e.submit("b", p)
    check("失败快照不会发布", 0, d)
    check("完成后取消", (True, True), (e.advance(b, 6), e.cancel(b)))
    publish(e, "c", (1, 2, 9, 9))
    a, d = e.retry("a", p)
    check("私有四个、公共两个，取大值且不拼接", 4, d)
    check("仅推进两个即可完成", True, e.advance(a, 2))
    check("费用只减本次公共两个", 4, e.finish(a))
    t, d = e.submit("x", p)
    check("结算发布全部整页", 6, d)
    check("全公共复用后直接失败", True, e.fail(t))
    publish(e, "替换", (7, 7))
    t, d = e.retry("x", p)
    check("被淘汰后，失败快照仍含启动复用的所有页面", 6, d)
    check("保留私有复用，再次失败", True, e.fail(t))
    t, d = e.retry("x", (8, 9))
    check("完全不同提示词无复用", 0, d)
    check("零进度失败", True, e.fail(t))
    t, d = e.retry("x", p)
    check("空快照完全替代旧快照", 0, d)


if __name__ == "__main__":
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    rejected()
    changed((1, 2, 3, 4), (9, 2, 3, 5))  # 对照，第二页也改变
    changed((1, 2, 3, 4), (9, 2, 3, 4))
    billing(2, (9, 8), True)  # 对照，保留原记录
    billing(1, (9, 8), False)  # 对照，仅交换结算顺序
    billing(1, (9, 8), True)
    billing(1, (1, 2, 3, 4), True)
    shelf()
    privacy()

