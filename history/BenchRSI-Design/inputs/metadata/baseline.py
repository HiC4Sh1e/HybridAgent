def pack(tables, slots):
    payload = bytearray()
    offsets = [0]
    for slot in slots:
        for page in tables[slot]:
            payload.extend(page.to_bytes(4, "little"))
        offsets.append(len(payload) // 4)
    return tuple(offsets), bytes(payload)
