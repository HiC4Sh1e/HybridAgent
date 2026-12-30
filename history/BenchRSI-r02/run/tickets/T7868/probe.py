"""在票据目录执行 py -3.10 -B probe.py。所有预期值均按合同手算。"""
from engine import Call, Trace, report
import sys

if __name__ == '__main__' and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

failed = []


def check(name, rule, calls, rows, wanted, limits=(1000, 1000, 1000),
          clocks=None, window=(0, 1000)):
    actual = report(calls, rows, clocks or {"w": 0}, window, limits)
    delta = {k: (wanted.get(k), actual.get(k)) for k in wanted.keys() | actual.keys()
             if k not in wanted or k not in actual or wanted[k] != actual[k]}
    print(name, rule)
    print("  预期", wanted)
    print("  实际", actual)
    if delta:
        failed.append(name)
        print("  失败，差异（预期，实际）", delta)
    else:
        print("  通过")
    return actual == wanted


def expected(samples, finished, qual, p95, good, busy, generated):
    n = len(samples)
    return dict(samples=samples, submitted=n, finished=finished,
                qualified=qual, pass_rate=qual/n if n else None,
                p95_ms=p95, good_tps=good, worker_ms=busy, generated_tps=generated)


def basic(status):
    ok = status == "ok"
    check("入口 " + status, "完整且三项恰达上限，取消则只计提交和物理工作",
          [Call("a", 0, status, 2)], [Trace("a", 0, 0, "w", 1, 1, 3, 0, 2, 4)],
          expected({"a": (4, 0, 4) if ok else None}, int(ok), int(ok),
                   4 if ok else None, 2 if ok else 0, 2, 2), (4, 0, 4))


def retry(short):
    rows = [
        Trace("a", 0, 0, "w", 1, 1, 2, 0, 1, 10),
        Trace("a", 0, 0, "w", 2, 2, 3, 1, 3, 7),
        Trace("a", 1, 0, "w", 3, 4, 5, 0, 1, None),
        Trace("a", 1, 0, "w", 4, 5, 6, 1, 1, short),
    ]
    check("C1 短块收于 " + str(short), "第7毫秒已缓存[1,4)，第10毫秒补齐[0,1)，四个位置同显",
          [Call("a", 0, "ok", 4)], rows[::-1],
          expected({"a": (10, 0, 10)}, 1, 1, 10, 4, 4, 6), (10, 0, 10))


def busy(intervals, union):
    calls = [Call(k, 0, "ok", 2) for k in "abc"[:len(intervals)]]
    rows = [Trace(c.key, 0, 0, "w", i, a, b, 0, 2, 15)
            for i, (c, (a, b)) in enumerate(zip(calls, intervals))]
    n = len(calls)
    check("C2 " + str(intervals), "同一 worker 的批次区间取并集，物理产出按行累加",
          calls, rows, expected({c.key: (15, 0, 15) for c in calls}, n, n, 15, 2*n, union, 2*n))


def boundaries():
    calls = [Call(k, t, s, 2) for k, t, s in [
        ("p", 70, "cancel"), ("x", 100, "ok"), ("y", 200, "error"),
        ("z", 300, "ok"), ("r", 1100, "ok")]]
    rows = [
        Trace("p", 0, 0, "w", 0, 89, 90, 0, 2, None),
        Trace("x", 0, 0, "w", 1, 1087, 1090, 0, 2, 1105),
        Trace("y", 0, 0, "w", 1, 1087, 1090, 0, 2, 1106),
        Trace("z", 0, 0, "v", 1, 1107, 1111, 0, 1, 1106),
    ]
    clocks = {"w": 10, "v": -10}
    check("窗口与终态", "end=100计产出，1100不计。两 worker 各忙3毫秒，窗后收包有效",
          calls, rows, expected({"x": (1005, 0, 1005), "y": None, "z": None},
                                1, 1, 1005, 2, 6, 2), (1005, 0, 1005), clocks, (100, 1100))
    check("无提交", "窗前请求仍有产出，达标率及空总体分位数均为空",
          calls[:1], rows[:1], expected({}, 0, 0, None, 0, 0, 2), clocks=clocks, window=(100, 1100))


def ranks():
    for n, gap in [(100, 18), (101, 0)]:
        rows = [Trace("a", 0, 0, "w", 0, 1, 2, 0, 1, 2),
                Trace("a", 0, 0, "w", 1, 3, 4, 1, n-1, 20)]
        check("P99 长度 " + str(n), "只有一个18毫秒间隔，99项取最大，100项取第99项",
              [Call("a", 0, "ok", n)], rows,
              expected({"a": (2, gap, 20)}, 1, int(n == 101), 20, n if n == 101 else 0, 2, n),
              (2, 0, 20))
    calls = [Call(str(i), 0, "ok", 2) for i in range(2, 22)]
    rows = [Trace(c.key, 0, 0, "w", 0, 1, 2, 0, 2, int(c.key)) for c in calls]
    check("P95 与批内多行", "20个完整样本取第19个，含超限请求。单批忙1毫秒",
          calls, rows, expected({i.key: (int(i.key), 0, int(i.key)) for i in calls},
                                20, 9, 20, 18, 1, 40), (30, 0, 10))


if __name__ == "__main__":
    basic("ok")
    basic("cancel")
    for at in (6, 8, 7):
        retry(at)
    busy([(1, 4), (2, 7)], 6)
    busy([(1, 4), (1, 7)], 6)
    busy([(1, 4), (2, 3), (10, 12)], 5)
    busy([(1, 4), (2, 4), (10, 12)], 5)
    boundaries()
    ranks()
    check("续传与迟到", "续传从下标1起，重算位置1仅展示一次，旧尝试晚到可补洞。半秒窗按两倍计速",
          [Call("a", 0, "ok", 4)],
          [Trace("a", 1, 1, "w", 3, 4, 6, 1, 2, 8),
           Trace("a", 0, 0, "w", 1, 1, 3, 0, 2, 9),
           Trace("a", 1, 1, "w", 2, 3, 4, 0, 1, 7)],
          expected({"a": (9, 0, 9)}, 1, 1, 9, 8, 5, 10), window=(0, 500))
    basic("ok")
    print("合同不符用例", failed)

