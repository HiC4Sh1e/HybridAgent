from base64 import b64decode
import torch
import numpy as np


def headers(state):
    if (type(state["version"]) is not int or type(state["engine"]["version"]) is not int
            or type(state["prefill_chunk"]) is not int):
        raise ValueError("invalid restart integer")


def unpack_page(data, template):
    """Keep the original decoder's acceptance set and return independent storage."""
    raw = b64decode(data, validate=True)
    if len(raw) != template.nbytes:
        raise ValueError("corrupt KV page")
    dtype = template.dtype
    if (template.device.type == "cpu" and raw and template.is_contiguous()
            and dtype in (torch.float32, torch.float16, torch.bfloat16)):
        buffer = bytearray(raw)
        if dtype == torch.float32:
            valid = np.isfinite(np.frombuffer(buffer, dtype=np.float32)).all()
        else:
            magnitude = np.frombuffer(buffer, dtype=np.uint16) & np.uint16(0x7fff)
            limit = 0x7c00 if dtype == torch.float16 else 0x7f80
            valid = magnitude.max() < limit
        if not valid:
            raise ValueError("non-finite KV page")
        return torch.frombuffer(buffer, dtype=dtype).view_as(template)
    page = torch.frombuffer(bytearray(raw), dtype=dtype).view_as(template)
    if not torch.isfinite(page).all().item():
        raise ValueError("non-finite KV page")
    return page
