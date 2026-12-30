"""从公开接口核对换环、复用和跨队列任意交叠时的准入。"""
from itertools import permutations, product

from engine import Engine, Exchange


def run_one(engine, op):
    return engine.run(((op,),))[0][0]


def expected_frame(op):
    # 依次把每张卡的原向量发送给它的后继。
    out = {}
    for i, sender in enumerate(op.ring):
        receiver = op.ring[(i + 1) % len(op.ring)]
        out[receiver] = tuple(x + y for x, y in
                              zip(op.inputs[receiver], op.inputs[sender]))
    return out


def check_ring():
    limits = {0: 1, 1: 1, 2: 1}
    data = {0: (1,), 1: (10,), 2: (100,)}
    first = Exchange((0, 1, 2), data)
    second = Exchange((0, 2, 1), data)
    engine = Engine(limits)
    start = run_one(engine, first)
    replay = run_one(engine, second)
    fresh = run_one(Engine(limits), second)
    same_wave = Engine(limits).run(((first, second),))
    print("R1 首波", first.ring, start)
    print("R1 次波", second.ring, "期望", expected_frame(second),
          "新实例", fresh, "原实例", replay)
    print("R1 同波同队列两步的实际结果", same_wave)
    assert start == expected_frame(first) and fresh == expected_frame(second)
    # 固定第一次捕获，逐个比较三卡环的旋转和反向。
    for ring in permutations(first.ring):
        op = Exchange(ring, data)
        print("复用方向检查", ring, "符合预期", run_one(engine, op) == expected_frame(op))


def two_cards(n):
    return Exchange((0, 1), {0: tuple(range(n)), 1: (10,) * n})


def slots(op):
    n = len(op.inputs[op.ring[0]])
    w = 1
    while w < n:
        w *= 2
    return w


def peak(wave, device):
    # 每条队列任选一步同时处于执行中。空闲只会减小占用。
    return max(sum(slots(op) for op in active if device in op.ring)
               for active in product(*wave))


def check_overlap():
    small, large = two_cards(1), two_cards(2)
    wave = ((large,), (small, large))
    print("Q1 队列槽宽", tuple(tuple(slots(op) for op in lane) for lane in wave))
    for capacity in (2, 3, 4):
        limits = {0: capacity, 1: 4}
        peaks = {dev: peak(wave, dev) for dev in limits}
        expected = all(peaks[dev] <= limits[dev] for dev in limits)
        got = Engine(limits).run(wave)
        print("Q1 容量", limits, "峰值", peaks, "预期准入", expected, "实际返回", got)
    errors = [0, 0]
    total = 0
    for a, b, c, d in product(map(two_cards, (1, 2, 3)), repeat=4):
        wave = ((a, b), (c, d))
        required = peak(wave, 0)
        for capacity in range(1, 9):
            admitted = Engine({0: capacity, 1: 8}).run(wave) is not None
            total += 1
            errors[0] += admitted and capacity < required
            errors[1] += not admitted and capacity >= required
    print("Q1 双队列各两步", total, "例，误准入", errors[0], "误拒绝", errors[1])


def check_boundaries():
    for n in (1, 2, 3, 4, 5, 7, 8, 9):
        op = two_cards(n)
        w = slots(op)
        if w > 1:
            assert Engine({0: w - 1, 1: w}).run(((op,),)) is None
        assert run_one(Engine({0: w, 1: w}), op) == expected_frame(op)
    ops = tuple(map(two_cards, (3, 4, 3)))
    assert Engine({0: 4, 1: 4}).run((ops,)) == (tuple(map(expected_frame, ops)),)
    print("通过：单步容量边界、同队列串行、同环宽度4的3/4/3行输入及输出裁剪")


if __name__ == "__main__":
    check_ring()
    check_overlap()
    check_boundaries()