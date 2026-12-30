from bisect import insort


def plan_wave(costs, slots, budget):
    """Simulate whole-row admission with mandatory head and earliest optimal indices."""
    kind, integer = type, int
    if (kind(costs) is not list or kind(slots) is not integer or not 1 <= slots <= 8
            or kind(budget) is not integer or budget < 0):
        raise ValueError("invalid planning input")
    for cost in costs:
        if kind(cost) is not integer or cost < 0:
            raise ValueError("invalid token cost")
    if not costs or costs[0] > budget:
        return ()
    n = len(costs)
    k = min(slots - 1, n - 1)
    if not k:
        return (0,)
    remaining = budget - costs[0]
    chosen = [0]
    if not remaining:
        start = 1
        for _ in range(k):
            try:
                index = costs.index(0, start)
            except ValueError:
                break
            chosen.append(index)
            start = index + 1
        return tuple(chosen)
    for i in range(1, n):
        if costs[i] <= remaining:
            chosen.append(i)
            remaining -= costs[i]
            if len(chosen) == k + 1:
                return tuple(chosen)

    remaining = budget - costs[0]
    chosen = [0]
    cheapest = []
    suffix = [None] * (n + 1)
    suffix[n] = [0]
    for i in range(n - 1, 0, -1):
        insort(cheapest, costs[i])
        if len(cheapest) > k:
            cheapest.pop()
        sums = [0]
        for cost in cheapest:
            sums.append(sums[-1] + cost)
        suffix[i] = sums
    need = k
    while suffix[1][need] > remaining:
        need -= 1
    for i in range(1, n):
        if not need:
            break
        tail = suffix[i + 1]
        if need <= len(tail) and costs[i] + tail[need - 1] <= remaining:
            chosen.append(i)
            remaining -= costs[i]
            need -= 1
    return tuple(chosen)
