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
    for i in range(1, n):
        item = (costs[i], i)
        if len(cheapest) < k or item < cheapest[-1]:
            insort(cheapest, item)
            if len(cheapest) > k:
                cheapest.pop()
    total = sum(x for x, i in cheapest)
    while total > remaining:
        total -= cheapest.pop()[0]
    # The witness contains the cheapest feasible completion of the current prefix.
    for i in range(1, n):
        if not cheapest:
            break
        item = (costs[i], i)
        if item in cheapest:
            cheapest.remove(item)
            total -= costs[i]
        elif costs[i] + total - cheapest[-1][0] <= remaining:
            total -= cheapest.pop()[0]
        else:
            continue
        remaining -= costs[i]
        chosen.append(i)
    return tuple(chosen)
