"""在当前目录运行 py -3.10 -B probe.py。只调用公开 CPU 模拟接口。"""
import sys
from itertools import product
from engine import Engine, Exchange


def step(ring, rows=1, offset=0):
    return Exchange(ring, {
        d: tuple(10**d + offset + i for i in range(rows)) for d in sorted(ring)
    })


def reference(op):
    # 直接按发送方向更新后继，始终使用原始输入。
    out = {}
    for src, dst in zip(op.ring, op.ring[1:] + op.ring[:1]):
        out[dst] = tuple(x + y for x, y in zip(op.inputs[src], op.inputs[dst]))
    return out


def peak_usage(wave, limits):
    # 队列独立，任一队列都能停留在本队列的任一步。
    # 占用非负，省去空闲队列状态不会漏掉峰值。
    peaks = dict.fromkeys(limits, 0)
    for active in product(*wave):
        used = dict.fromkeys(limits, 0)
        for op in active:
            width = 1
            while width < len(op.inputs[op.ring[0]]):
                width *= 2
            for d in op.ring:
                used[d] += width
        for d in limits:
            peaks[d] = max(peaks[d], used[d])
    return peaks


def check(label, engine, limits, wave):
    peaks = peak_usage(wave, limits)
    expected = None
    if all(peaks[d] <= limits[d] for d in limits):
        expected = tuple(tuple(reference(op) for op in lane) for lane in wave)
    actual = engine.run(wave)
    print(label, '容量', limits, '峰值', peaks, '预期', expected, '实测', actual,
          '一致' if actual == expected else '失配')


def main():
    if not sys.stdout.isatty() and hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    limits = {0: 1, 1: 1}
    e = Engine(limits)
    lane = (Exchange((0, 1), {0: (2,), 1: (-5,)}),)
    check('单队列', e, limits, (lane,))
    check('同步超限', e, limits, (lane, lane))
    check('拒绝后重试', e, limits, (lane,))

    limits = {0: 4, 1: 4, 2: 4}
    e = Engine(limits)
    forward = step((0, 1, 2))
    reverse = step((0, 2, 1))
    check('首次正向', e, limits, ((forward,),))
    check('循环移位并更换输入', e, limits, ((step((1, 2, 0), offset=3),),))
    check('R1 同实例反向', e, limits, ((reverse,),))
    check('R1 新实例反向对照', Engine(limits), limits, ((reverse,),))
    check('R1 单队列连续换向', Engine(limits), limits, ((forward, reverse),))
    check('同宽不同行数', e, limits, ((step(forward.ring, 3), step(forward.ring, 4, -7)),))

    a = step((0, 1), 3)
    b = step((0, 2))
    c = step((0, 2), 3)
    wave = ((a,), (b, c))
    limits = {0: 5, 1: 4, 2: 4}
    check('R2 大步对齐', Engine(limits), limits, ((a,), (c, b)))
    check('R2 大步错开', Engine(limits), limits, wave)
    check('R2 交换队列', Engine(limits), limits, wave[::-1])
    limits[0] = 8
    check('R2 峰值恰等于容量', Engine(limits), limits, wave)


if __name__ == '__main__':
    main()

