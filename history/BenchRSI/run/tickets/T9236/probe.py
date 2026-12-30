"""从本目录执行 py -3.10 -B probe.py，以公开接口返回值复核合同。"""
import sys

from engine import Pool


def replay(label, slots, budget, steps):
    print(f"\n{label}  Pool({slots}, {budget})")
    pool = Pool(slots, budget)
    first = None
    for step, (method, args, expected) in enumerate(steps, 1):
        try:
            actual = getattr(pool, method)(*args)
        except (ValueError, KeyError) as exc:
            actual = type(exc).__name__
        if actual != expected and first is None:
            first = step
        print(f"{step:2d} {method}{args!r}  期望={expected!r}  实际={actual!r}")
    print("首次偏差步骤 =", first if first is not None else "无")


def start(user, key, tokens, expected):
    return "start", (user, key, tokens), expected


def finish(user, key):
    return "finish", (user, key), None


def cancel(user, key):
    return "cancel", (user, key), None


A, B, C = (1,), (2,), (3,)


def publish(token):
    return [start("seed", "k", token, 0), finish("seed", "k")]


def rejection_cases():
    # 额度为 1。多出两个 token 时，命中与未命中的拒绝都应保持原次序。
    for label, prefix in [("miss", (9,)), ("newest", B), ("oldest", A)]:
        tokens = prefix + (7, 8)
        replay("LRU/" + label, 2, 1,
               publish(A) + publish(B) + [start("u", "x", tokens, None)] +
               publish(C) + [start("v", "a", A, 0), cancel("v", "a"),
                             start("v", "b", B, 1), cancel("v", "b")])
    # 成功借用才把 A 移至最近，取消时不回滚本次有效借用。
    replay("LRU/accepted", 2, 1, publish(A) + publish(B) +
           [start("u", "x", A + (7,), 1), cancel("u", "x")] +
           publish(C) + [start("v", "a", A, 1), start("v", "b", B, 0)])


def reader_cases():
    # 两个冷请求都要发布 A。仅交换第二次发布与读者借用的顺序。
    pending = [start("u", "k", A, 0), start("w", "k", A, 0), finish("u", "k")]
    hold = start("r", "k", A, 1)
    done = finish("w", "k")
    for label, middle in [("early", [done, hold]), ("cancel", [hold, cancel("w", "k")]),
                          ("late", [hold, done])]:
        replay("PIN/" + label, 1, 1, pending + middle + publish(B) +
               [start("v", "a", A, 1), cancel("v", "a"),
                start("v", "b", B, 0), cancel("v", "b"), cancel("r", "k")])
    # 最后一位读者正常归还后允许替换。
    replay("PIN/released", 1, 1, pending + [hold, done, cancel("r", "k")] +
           publish(B) + [start("v", "a", A, 0), start("v", "b", B, 1)])


def checks():
    replay("budget-and-keys", 1, 1, [
        start("u", "k", A, 0), start("u", "k", B, "ValueError"),
        start("u", "other", A, None), start("v", "k", A, 0),
        cancel("u", "k"), ("finish", ("u", "k"), "KeyError"),
        start("u", "k", A, 0), finish("u", "k"), cancel("v", "k"),
        start("u", "k", B, 0), start("u", "exact", A, 1),
        cancel("u", "exact"), cancel("u", "k")])
    replay("prefix", 2, 2, publish(A) + [
        start("u", "k", A+B, 1), finish("u", "k"),
        start("v", "x", A+B+C, 2), start("v", "y", A+C, 1),
        start("v", "z", B, None), cancel("v", "x"), cancel("v", "y"),
        start("v", "z", B, 0), cancel("v", "z")])


if __name__ == "__main__":
    if not sys.stdout.isatty() and hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    checks()
    rejection_cases()
    reader_cases()


