"""在当前目录运行 py -3.10 -B probe.py，仅测试 CPU 控制面。"""
import sys
from itertools import permutations, product
from engine import Engine, Exchange


def reference(wave, limits):
    # 各队列各选一步同时运行，覆盖可能的峰值。少选队列不会增加占用。
    for active in product(*wave):
        for device, capacity in limits.items():
            used = 0
            for step in active:
                if device in step.inputs:
                    width = 1
                    while width < len(step.inputs[device]):
                        width *= 2
                    used += width
            if used > capacity:
                return None
    return tuple(tuple(send(step) for step in queue) for queue in wave)


def send(step):
    out = {}
    for i, src in enumerate(step.ring):
        dst = step.ring[(i + 1) % len(step.ring)]
        out[dst] = tuple(x + y for x, y in zip(step.inputs[src], step.inputs[dst]))
    return out


def compare(label, engine, limits, wave):
    expected = reference(wave, limits)
    actual = engine.run(wave)
    print(label, '预期', expected, '实际', actual, '一致', expected == actual)
    return actual == expected


def admission():
    a = Exchange((0, 1), {0: (2,), 1: (3,)})
    b = Exchange((2, 3), {2: (7,), 3: (11,)})
    c = Exchange((0, 2), {0: (13,), 2: (17,)})
    limits = dict.fromkeys(range(4), 1)
    e = Engine(limits)
    compare('单步', e, limits, ((a,),))
    compare('同位置超限', e, limits, ((a,), (a,)))
    compare('拒绝后再提交', e, limits, ((a,),))
    compare('串行释放', e, limits, ((a, b, c),))
    wave = ((a,), (b, c))
    print('Q1 合法时序为 a 与 b 同时启动，b 完成后启动 c，a 仍运行，卡 0 需要两个槽')
    compare('Q1 错位超限', Engine(limits), limits, wave)
    compare('Q1 调换队列', Engine(limits), limits, wave[::-1])
    compare('Q1 交换 b 和 c', Engine(limits), limits, ((a,), (c, b)))
    more = {**limits, 0: 2}
    compare('Q1 只增加卡 0 容量', Engine(more), more, wave)


def replay():
    limits = dict.fromkeys(range(3), 4)
    inputs = {0: (1,), 1: (10,), 2: (100,)}
    a = Exchange((0, 1, 2), inputs)
    b = Exchange((0, 2, 1), inputs)
    compare('G1 独立 B', Engine(limits), limits, ((b,),))
    e = Engine(limits)
    for label, op in [('首次 A', a), ('重放 B', b), ('再次 A', a)]:
        compare('G1 ' + label, e, limits, ((op,),))
    print('G1 两个签名', a.signature(), b.signature())
    compare('G1 同波串行 A、B', Engine(limits), limits, ((a, b),))
    for ring in permutations(a.ring):
        compare('G1 A 后排列 ' + str(ring), e, limits, ((Exchange(ring, inputs),),))
    e = Engine(limits)
    for n in (3, 4, 3):
        values = {d: tuple(d * 10 - i for i in range(n)) for d in range(3)}
        op = Exchange(a.ring, values)
        compare('同向行数 ' + str(n), e, limits, ((op,),))
    compare('三行占四槽', Engine(dict.fromkeys(limits, 3)), dict.fromkeys(limits, 3), ((op,),))


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    admission()
    replay()
