from base64 import b64decode

import numpy as np
import torch

from hybridinfer.core.snapshot import unpack_page


def load_pages(encoded, pool):
    """Populate unpublished page slots. Discard this pool on any error."""
    if not isinstance(encoded, list) or len(encoded) > pool.capacity:
        raise ValueError("invalid page list")
    if not encoded:
        return
    data = pool.data
    size = data[0].nbytes
    dtype = data.dtype
    if (data.device.type != "cpu" or not data.is_contiguous() or not size
            or dtype not in (torch.float32, torch.float16, torch.bfloat16)):
        for i, text in enumerate(encoded):
            if type(text) not in (str, bytes):
                raise ValueError("invalid page type")
            data[i].copy_(unpack_page(text, data[i]))
        return
    if dtype == torch.float32:
        word, mask = np.uint32, np.uint32(0x7f800000)
    else:
        word = np.uint16
        mask = word(0x7c00 if dtype == torch.float16 else 0x7f80)
    dst = memoryview(data.view(torch.uint8).numpy()).cast("B")
    period = 0
    for i, text in enumerate(encoded):
        if type(text) not in (str, bytes):
            raise ValueError("invalid page type")
        off = i * size
        if i:
            j = i - period if period else 0
            if type(text) is type(encoded[j]) and text == encoded[j]:
                if not period:
                    period = i
                dst[off:off + size] = dst[j * size:(j + 1) * size]
                continue
        raw = b64decode(text, validate=True)
        if len(raw) != size:
            raise ValueError("corrupt KV page")
        if (np.frombuffer(raw, dtype=word) & mask).max() == mask:
            raise ValueError("non-finite KV page")
        dst[off:off + size] = raw
