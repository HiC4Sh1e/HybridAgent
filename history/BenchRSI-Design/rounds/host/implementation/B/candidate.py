from array import array


def pack(tables, slots):
    if not slots:
        return (0,), b""
    if len(slots) == 1:
        row = tables[slots[0]]
        n = len(row)
        return (0, n), array("I", row).tobytes() if n else b""

    offsets = [0]
    parts = []
    total = 0
    for slot in slots:
        row = tables[slot]
        total += len(row)
        offsets.append(total)
        if row:
            parts.append(array("I", row))
    payload = b"".join(parts)
    return tuple(offsets), payload
