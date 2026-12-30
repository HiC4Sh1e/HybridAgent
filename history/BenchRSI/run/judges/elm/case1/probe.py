"""在当前目录用 py -3.10 -B probe.py 复核 CPU 模拟器。"""
from itertools import product
from engine import Engine, Exchange


def slots(step):
    n = 1
    while n < len(next(iter(step.inputs.values()))):
        n *= 2
    return n


def usage(limits, active):
    return {d: sum(slots(s) for s in active if d in s.ring) for d in limits}


def reference(step):
    # 用源卡向后继推送，直接逐行读取两个原始向量。
    x, ring = step.inputs, step.ring
    return {dst: tuple(x[src][i] + x[dst][i] for i in range(len(x[src])))
            for src, dst in zip(ring, ring[1:] + ring[:1])}


def check(label, engine, limits, wave):
    # 每条队列可以任意推进到任一步。空闲只会减小占用。
    expected = None
    for pos in product(*(range(len(q)) for q in wave)):
        use = usage(limits, [q[i] for q, i in zip(wave, pos)])
        if any(use[d] > limits[d] for d in limits):
            print(label, '超限位置(从0计)', pos, '逐卡占用', use, '容量', limits)
            break
    else:
        expected = tuple(tuple(map(reference, q)) for q in wave)
    got = engine.run(wave)
    print(label, '期望', expected, '实际', got, '一致' if expected == got else '失配')
    return expected == got


def admission():
    small = Exchange((0, 1), {0: (2,), 1: (-1,)})
    big = Exchange((0, 1), {0: (1, 2), 1: (10, 20)})
    base = {0: 1, 1: 2}
    engine = Engine(base)
    check('单步', engine, base, ((small,),))
    check('同位拒绝', engine, base, ((small,), (small,)))
    check('拒绝后重试', engine, base, ((small,),))
    cap = {0: 3, 1: 4}
    stagger = ((big,), (small, big))
    print('Q1 同序号逐卡占用', usage(cap, (big, small)), usage(cap, (big,)))
    for label, limits, wave in [
        ('Q1 错位', cap, stagger),
        ('Q1 对齐', cap, ((big,), (big, small))),
        ('Q1 互换队列', cap, stagger[::-1]),
        ('Q1 提高卡0容量', {0: 4, 1: 4}, stagger),
        ('Q1 单队列串行', cap, ((big, small, big),)),
    ]:
        check(label, Engine(limits), limits, wave)


def replay():
    cap = {0: 4, 1: 4, 2: 4}
    x = {0: (1,), 1: (10,), 2: (100,)}
    a = Exchange((0, 1, 2), x)
    b = Exchange((0, 2, 1), x)
    rot = Exchange((1, 2, 0), x)
    print('G1 签名', a.signature(), b.signature(), rot.signature())
    for ops, labels in [((a, b, a), 'ABA'), ((b, a, b), 'BAB'), ((a, rot), 'AR')]:
        engine = Engine(cap)
        for i, (op, name) in enumerate(zip(ops, labels)):
            check(f'G1 {labels} 第{i+1}波 {name}', engine, cap, ((op,),))
    check('G1 同队列', Engine(cap), cap, ((a, b),))
    three = Exchange(a.ring, {d: v * 3 for d, v in x.items()})
    four = Exchange(a.ring, {d: (d, d+1, d+2, d+3) for d in reversed(x)})
    check('同向3行、4行、3行', Engine(cap), cap, ((three, four, three),))


if __name__ == '__main__':
    admission()
    replay()
