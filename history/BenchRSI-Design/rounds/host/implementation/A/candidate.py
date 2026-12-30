from array import array


def pack(tables, slots):
    if not slots:
        return (0,), b""
    if len(slots) == 1:
        row = array("I", tables[slots[0]])
        return (0, len(row)), row.tobytes()

    count = 0
    offsets = [0]
    chunks = []
    for slot in slots:
        row = array("I", tables[slot])
        chunks.append(row)
        count += len(row)
        offsets.append(count)
    return tuple(offsets), b"".join(chunks)
