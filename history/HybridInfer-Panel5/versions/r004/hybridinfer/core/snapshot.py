"""JSON restart contract for trusted, identical local decoders."""
from base64 import b64decode, b64encode
from dataclasses import dataclass
import hashlib

import numpy as np
import torch

from .cache import Cursor, PrefixStore, WindowPages, decode_ids, encode_ids


def _model_tag(engine):
    cfg = engine.config
    identity = (cfg.heads, cfg.dim, cfg.vocab_size, cfg.window, cfg.layers, str(engine.dtype))
    digest = hashlib.sha256(repr(identity).encode())
    for name, t in engine.model.state_dict().items():
        digest.update(name.encode())
        digest.update(t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes())
    return digest.hexdigest()


def _pack(blob):
    return b64encode(blob).decode("ascii")


def pack_page(page):
    return _pack(page.cpu().contiguous().view(torch.uint8).numpy().tobytes())


def unpack_page(data, template):
    """Keep the original decoder's acceptance set and return independent storage."""
    raw = b64decode(data, validate=True)
    if len(raw) != template.nbytes:
        raise ValueError("corrupt KV page")
    dtype = template.dtype
    if (template.device.type == "cpu" and raw and template.is_contiguous()
            and dtype in (torch.float32, torch.float16, torch.bfloat16)):
        if dtype == torch.float32:
            word, mask = np.uint32, np.uint32(0x7f800000)
        else:
            word = np.uint16
            mask = word(0x7c00 if dtype == torch.float16 else 0x7f80)
        if (np.frombuffer(raw, dtype=word) & mask).max() == mask:
            raise ValueError("non-finite KV page")
        return torch.frombuffer(bytearray(raw), dtype=dtype).view_as(template)
    page = torch.frombuffer(bytearray(raw), dtype=dtype).view_as(template)
    if not torch.isfinite(page).all().item():
        raise ValueError("non-finite KV page")
    return page


def _stable_pages(encoded):
    if type(encoded) is list:
        return encoded
    if not issubclass(type(encoded), list):
        raise ValueError("invalid page list")
    return list.copy(encoded)


def load_pages(encoded, pool, *, route=None, migrating=False):
    """Populate unpublished page slots. Discard this pool on any error."""
    encoded = _stable_pages(encoded)
    if len(encoded) > pool.capacity:
        raise ValueError("invalid page list")
    if not encoded:
        return
    data = pool.data
    size = data[0].nbytes
    dtype = data.dtype
    if (data.device.type != "cpu" or not data.is_contiguous() or not size
            or dtype not in (torch.float32, torch.float16, torch.bfloat16)):
        for i, text in enumerate(encoded):
            if type(text) is not str and type(text) is not bytes:
                raise ValueError("invalid page type")
            data[i].copy_(unpack_page(text, data[i]))
        return
    if dtype == torch.float32:
        word, mask = np.uint32, np.uint32(0x7f800000)
    else:
        word = np.uint16
        mask = word(0x7c00 if dtype == torch.float16 else 0x7f80)
    dst = data.view(torch.uint8).numpy().reshape(pool.capacity, size)
    # Keep the lookup cursor independent from the FIFO replacement position.
    replace = (route is not None and dtype == torch.float32
               and route.select(migrating) == "Y")
    oldest = 0
    reps = []
    start = 0
    for i, text in enumerate(encoded):
        if type(text) is not str and type(text) is not bytes:
            raise ValueError("invalid page type")
        count = len(reps)
        found = False
        for offset in range(count):
            pos = (start + offset) % count
            key, slot = reps[pos]
            if type(key) is type(text) and key == text:
                dst[i] = dst[slot]
                start = pos + 1
                found = True
                break
        if found:
            continue
        raw = b64decode(text, validate=True)
        if len(raw) != size:
            raise ValueError("corrupt KV page")
        if (np.frombuffer(raw, dtype=word) & mask).max() == mask:
            raise ValueError("non-finite KV page")
        dst[i] = np.frombuffer(raw, dtype=np.uint8)
        if count < 8:
            reps.append((text, i))
            start = count + 1
        elif replace:
            reps[oldest] = (text, i)
            oldest = (oldest + 1) % 8
            start = oldest


@torch.inference_mode()
def export_state(engine):
    """Export only referenced pages, including unconsumed anchors."""
    pages = engine.pages
    used = [i for i,n in enumerate(pages.refs) if n]
    remap = {page: i for i,page in enumerate(used)}

    def row(cursor):
        return [remap[cursor.page], cursor.length, cursor.anchor.item(), cursor.fresh]

    if not all(type(key) in (str,int) for key in engine.active_ids):
        raise ValueError("restart requires string or integer request IDs")
    return dict(version=1, model=_model_tag(engine), serial=engine._serial,
                pages=[pack_page(pages.data[i]) for i in used],
                prefixes=[[_pack(k),row(c)] for k,c in engine.prefixes.entries.items()],
                active=[[k,row(c)] for k,c in engine._active.items()])


@dataclass
class _RestoredState:
    active: dict
    pages: WindowPages
    prefixes: PrefixStore
    serial: int

    def install(self, engine):
        # A single-owner worker runs no request callbacks during the swap.
        engine._packed = None
        engine._active = self.active
        engine.pages = self.pages
        engine.prefixes = self.prefixes
        engine._serial = self.serial


def import_state(engine, state, *, route=None, migrating=False):
    prepare_state(engine, state, route=route, migrating=migrating).install(engine)


@torch.inference_mode()
def prepare_state(engine, state, *, route=None, migrating=False):
    """Stage all device resources so a scheduler can also check row metadata."""
    engine._require_open()
    if (type(state.get("version")) is not int or state["version"] != 1
            or state.get("model") != _model_tag(engine)):
        raise ValueError("model, dtype or restart version mismatch")
    cfg = engine.config
    if len(state["prefixes"]) > cfg.prefix_capacity or len(state["active"]) > cfg.max_batch_size:
        raise ValueError("restart exceeds cache or batch capacity")
    if type(state["serial"]) is not int or state["serial"] < 0:
        raise ValueError("invalid request counter")
    pool = WindowPages(cfg, engine.device, engine.dtype)
    page_blobs = _stable_pages(state["pages"])
    load_pages(page_blobs, pool, route=route, migrating=migrating)

    def restore(fields):
        page, length, token, fresh = fields
        if (type(page) is not int or not 0 <= page < len(page_blobs) or
                type(length) is not int or not 1 <= length <= cfg.max_seq_len or
                type(token) is not int or not 0 <= token < cfg.vocab_size or
                type(fresh) is not bool):
            raise ValueError("invalid cursor")
        pool.refs[page] += 1
        anchor = torch.tensor(token, dtype=torch.long, device=engine.device)
        return Cursor(page, length, anchor, fresh)

    prefixes = PrefixStore(cfg.prefix_capacity, pool)
    for encoded, fields in state["prefixes"]:
        key = b64decode(encoded, validate=True)
        cur = restore(fields)
        if (not cur.fresh or cur.length*4 != len(key) or key in prefixes.entries
                or encode_ids(decode_ids(key), cfg) != key):
            raise ValueError("invalid cached prefix")
        prefixes.entries[key] = cur

    active = {}
    for rid, fields in state["active"]:
        if type(rid) not in (int,str) or rid in active:
            raise ValueError("invalid request ID")
        active[rid] = restore(fields)

    if not all(pool.refs[:len(page_blobs)]):
        raise ValueError("unreferenced restart page")
    pool.free = [i for i in pool.free if not pool.refs[i]]
    engine.synchronize()
    return _RestoredState(active, pool, prefixes, state["serial"])
