import torch
from base64 import b64decode,b64encode

def unpack_page(data,template):
    import numpy as np
    n=template.nbytes
    if template.device.type!='cpu' or template.dtype not in (torch.float32,torch.float16,torch.bfloat16):
        raw=bytearray(b64decode(data,validate=True))
        if len(raw)!=n:raise ValueError("corrupt KV page")
        page=torch.frombuffer(raw,dtype=template.dtype).view_as(template)
        if not torch.isfinite(page).all().item():raise ValueError("non-finite KV page")
        return page
    if len(data)!=4*((n+2)//3):raise ValueError("corrupt KV page")
    if isinstance(data,str):data=data.encode("ascii")
    raw=b64decode(data,validate=True)
    if len(raw)!=n:raise ValueError("corrupt KV page")
    r=n%3
    if r:
        last=data[-4:]
        if last!=b64encode(raw[-r:]):raise ValueError("noncanonical tail")
    if n==0:return torch.empty(template.shape,dtype=template.dtype)
    if template.dtype==torch.float32:
        valid=np.isfinite(np.frombuffer(raw,dtype=np.float32)).all()
    else:
        mask=np.uint16(0x7c00 if template.dtype==torch.float16 else 0x7f80)
        valid=(np.frombuffer(raw,dtype=np.uint16)&mask).max()!=mask
    if not valid:raise ValueError("non-finite KV page")
    return torch.frombuffer(bytearray(raw),dtype=template.dtype).view_as(template)
