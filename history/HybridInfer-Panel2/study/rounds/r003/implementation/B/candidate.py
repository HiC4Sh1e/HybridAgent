"""Single-owner CPU restart for a chunked ContinuousBatcher."""
from base64 import b64decode
from collections import OrderedDict

import numpy as np
import torch

from hybridinfer.core.cache import Cursor, PrefixStore, WindowPages, decode_ids, encode_ids
from hybridinfer.core.engine import Engine, PartialPrefill
from hybridinfer.core.scheduler import ContinuousBatcher, _Request, _check_limits, _pending_request
from hybridinfer.core.snapshot import _RestoredState, _model_tag, unpack_page
from hybridinfer.models.local import EngineConfig, LocalDecoder


def _float_page(encoded, nbytes, shape):
    raw = b64decode(encoded, validate=True)
    if len(raw) != nbytes:
        raise ValueError("corrupt KV page")
    view = np.frombuffer(raw, dtype=np.float32).reshape(shape)
    if not np.isfinite(view).all():
        raise ValueError("non-finite KV page")
    return view


def _restore_rows(engine: Engine, state, pool: WindowPages):
    cfg: EngineConfig = engine.config
    count = len(state["pages"])
    if (len(state["prefixes"]) > cfg.prefix_capacity
            or len(state["active"]) > cfg.max_batch_size or count > pool.capacity):
        raise ValueError("restart exceeds capacity")
    serial = state["serial"]
    if type(serial) is not int or serial < 0:
        raise ValueError("invalid request counter")

    def restore(fields):
        page, length, token, fresh = fields
        if (type(page) is not int or not 0 <= page < count
                or type(length) is not int or not 1 <= length <= cfg.max_seq_len
                or type(token) is not int or not 0 <= token < cfg.vocab_size
                or type(fresh) is not bool):
            raise ValueError("invalid cursor")
        pool.refs[page] += 1
        anchor = torch.tensor(token, dtype=torch.long, device=engine.device)
        return Cursor(page, length, anchor, fresh)

    prefixes = PrefixStore(cfg.prefix_capacity, pool)
    for encoded, fields in state["prefixes"]:
        key = b64decode(encoded, validate=True)
        cur = restore(fields)
        if (not cur.fresh or cur.length * 4 != len(key) or key in prefixes.entries
                or encode_ids(decode_ids(key), cfg) != key):
            raise ValueError("invalid cached prefix")
        prefixes.entries[key] = cur

    active = {}
    for rid, fields in state["active"]:
        if type(rid) not in (int, str) or rid in active:
            raise ValueError("invalid active ID")
        active[rid] = restore(fields)
    if not all(pool.refs[:count]):
        raise ValueError("unreferenced restart page")
    # All used pages are the dense interval [0, count).
    if count:
        del pool.free[-count:]
    return _RestoredState(active, pool, prefixes, serial)


def _restore_requests(cfg, state, active, pending):
    running = {}
    for row in state["running"]:
        rid = row["id"]
        if (type(rid) not in (int, str) or rid not in active
                or rid in pending or rid in running):
            raise ValueError("invalid running ID")
        cur = active[rid]
        remaining, stop, hits = row["remaining"], row["eos_token_id"], row["prefix_hits"]
        _check_limits(cfg, remaining, stop, cfg.max_seq_len - cur.length + int(cur.fresh))
        if cur.fresh:
            if type(hits) is not int or not 0 <= hits <= cur.length:
                raise ValueError("invalid first-token hit count")
        elif hits is not None:
            raise ValueError("prefix hits already delivered")
        running[rid] = _Request([], remaining, stop, hits)
    if tuple(running) != tuple(active):
        raise ValueError("running order differs from engine rows")
    return running


def _restore_pages(cfg, state, data, pending, running):
    # Only the inactive pool is exposed as a writable NumPy view.
    fast = data.device.type == "cpu" and data.dtype == torch.float32 and data.is_contiguous()
    if fast:
        dst = data.numpy()
        shape, nbytes = dst.shape[1:], dst[0].nbytes

    partial = None
    p = state["partial"]
    if p is not None:
        rid, offset, hits = p["id"], p["offset"], p["hits"]
        if (not pending or type(rid) not in (int, str) or rid != next(iter(pending))
                or len(running) >= cfg.max_batch_size
                or type(offset) is not int or type(hits) is not int
                or not 0 <= hits < offset < len(pending[rid].ids)):
            raise ValueError("invalid pending prefill position")
        if fast:
            page = torch.from_numpy(_float_page(p["page"], nbytes, shape).copy())
        else:
            page = unpack_page(p["page"], data[0]).to(data.device)
        partial = PartialPrefill(offset, hits, page)

    for i, encoded in enumerate(state["engine"]["pages"]):
        if fast:
            dst[i] = _float_page(encoded, nbytes, shape)
        else:
            data[i].copy_(unpack_page(encoded, data[i]))
    return partial


class Switch:
    """Own one scheduler. Its decoder and config are read-only between invalidations."""

    def __init__(self, queue: ContinuousBatcher, generation: int):
        if type(generation) is not int or generation < 0:
            raise ValueError("generation must be a non-negative integer")
        self.current = queue
        self.generation = generation
        self.invalidate_model_tag()

    def invalidate_model_tag(self):
        """Call before replacing the decoder or changing its weights or config."""
        self._decoder: LocalDecoder | None = None
        self._tag = None
        self._spare = None

    def _check_model(self, engine, state):
        if self._decoder is not engine.model or self._tag is None:
            self.invalidate_model_tag()
            self._tag = _model_tag(engine)
            self._decoder = engine.model
        if state.get("model") != self._tag:
            raise ValueError("model or dtype mismatch")

    @torch.inference_mode()
    def _prepare(self, state):
        queue = self.current
        engine = queue.engine
        engine._require_open()
        queue._check_ownership()
        cfg = engine.config
        inner = state["engine"]
        if (not queue.chunked_prefill or type(state["version"]) is not int
                or state["version"] != 2 or type(inner.get("version")) is not int
                or inner["version"] != 1 or type(state["prefill_chunk"]) is not int
                or state["prefill_chunk"] != cfg.prefill_chunk
                or not isinstance(state["pending"], list)
                or not isinstance(state["running"], list)):
            raise ValueError("invalid scheduler format or prefill budget")
        self._check_model(engine, inner)

        pending = OrderedDict()
        for row in state["pending"]:
            rid = row["id"]
            if (type(rid) not in (int, str) or rid in pending
                    or not isinstance(row["token_ids"], list)):
                raise ValueError("invalid pending request")
            pending[rid] = _pending_request(
                cfg, row["token_ids"], row["remaining"], row["eos_token_id"])

        pool = self._spare
        if pool is None:
            pool = self._spare = WindowPages(cfg, engine.device, engine.dtype)
        else:
            # A failed attempt may have written any subset of the spare pages.
            # Every referenced page is overwritten before publication.
            pool.refs = [0] * pool.capacity
            pool.free = list(range(pool.capacity - 1, -1, -1))
            pool.copies = 0
        staged = _restore_rows(engine, inner, pool)
        running = _restore_requests(cfg, state, staged.active, pending)
        partial = _restore_pages(cfg, state, pool.data, pending, running)
        engine.synchronize()
        return staged, pending, running, partial

    def install(self, generation, state):
        if type(generation) is not int or generation <= self.generation:
            return False
        try:
            staged, pending, running, partial = self._prepare(state)
        except Exception:
            return False

        # No callbacks or validation in this single-owner commit section.
        queue = self.current
        engine = queue.engine
        old_pool = engine.pages
        staged.install(engine)
        queue.pending = pending
        queue.running = running
        queue._partial = partial
        self._spare = old_pool
        self.generation = generation
        return True
