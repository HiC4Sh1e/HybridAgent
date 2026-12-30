"""在当前目录运行 py -3.10 -B probe.py，仅调用给定 CPU 模拟器。"""
from engine import Engine, Exchange


def slots(op):
    size = 1
    while size < len(op.inputs[op.ring[0]]):
        size *= 2
    return size


def reference(op):
    # 从每个发送方出发，按本次环顺序把原始向量送给下一卡。
    out = {}
    for src, dst in zip(op.ring, op.ring[1:] + op.ring[:1]):
        out[dst] = tuple(x + y for x, y in zip(op.inputs[src], op.inputs[dst]))
    return out


def compare(label, instance, limits, wave):
    # 队内串行，故每队至多贡献一个峰值。各队可独立延长某一步，
    # 使同一卡上的所有队内峰值重叠，故上界可达。
    peak = {
        d: sum(max((slots(op) for op in q if d in op.ring), default=0)
               for q in wave)
        for d in limits
    }
    expect = None
    if all(peak[d] <= limits[d] for d in limits):
        expect = tuple(tuple(reference(op) for op in q) for q in wave)
    actual = instance.run(wave)
    print(label, '容量', limits, '可达峰值', peak)
    print('  期望', expect, '实际', actual, '一致' if expect == actual else '偏差')


def admission():
    small = Exchange((0, 1), {0: (1,), 1: (2,)})
    large = Exchange((0, 1), {0: (1, 2), 1: (3, 4)})
    base = {0: 1, 1: 1}
    e = Engine(base)
    compare('单步', e, base, ((small,),))
    compare('同位置超限', e, base, ((small,), (small,)))
    compare('拒绝后再试', e, base, ((small,),))
    wave = ((large,), (small, large))
    for label, cap, w in [
        ('A 错位', 3, wave),
        ('A 交换队列', 3, wave[::-1]),
        ('A 对齐大步', 3, ((large,), (large, small))),
        ('A 容量恰够', 4, wave),
        ('A 同队串行', 2, ((large, small, large),)),
    ]:
        limits = {0: cap, 1: 4}
        compare(label, Engine(limits), limits, w)


def replay():
    limits = {0: 4, 1: 4, 2: 4}
    x = Exchange((0, 1, 2), {0: (1,), 1: (2,), 2: (4,)})
    y = Exchange((0, 2, 1), x.inputs)
    rot = Exchange((1, 2, 0), {0: (10,), 1: (20,), 2: (40,)})
    e = Engine(limits)
    compare('B 首波正向', e, limits, ((x,),))
    compare('B 次波反向', e, limits, ((y,),))
    compare('B 旋转并换输入', e, limits, ((rot,),))
    compare('B 新实例反向', Engine(limits), limits, ((y,),))
    compare('B 同队反向在前', Engine(limits), limits, ((y, x),))
    compare('B 同波跨队', Engine(limits), limits, ((x,), (y,)))
    three = Exchange(x.ring, {d: (d, d+1, d+2) for d in x.ring})
    four = Exchange(x.ring, {d: (d, d+1, d+2, d+3) for d in x.ring})
    compare('同宽不同长度', e, limits, ((three, four, three),))


if __name__ == '__main__':
    admission()
    replay()