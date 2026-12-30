from itertools import repeat
from operator import is_
from hybridinfer.core.scheduler import _Request, _check_limits
from hybridinfer.core.cache import encode_ids, decode_ids


def submit_group(self, rows):
    """Validate an iterable before publishing any new requests. No reentrant writes."""
    if getattr(self, "_submitting", False):
        raise RuntimeError("recursive group submission")
    self._submitting = True
    try:
        cfg = self.engine.config
        staged = {}
        stable = (type(rows) is list or type(rows) is tuple) and all(
            type(row) is tuple and len(row) == 4 for row in rows)
        cache = {}
        for rid, prompt, count, stop in rows:
            if type(rid) is not int and type(rid) is not str:
                raise TypeError("invalid request ID")
            if rid in self.pending or rid in self.running or rid in staged:
                raise ValueError("duplicate request ID")
            if type(prompt) is not list and type(prompt) is not tuple:
                raise ValueError("expected a list or tuple")
            length = len(prompt)
            if not 0 < length <= cfg.max_seq_len:
                raise ValueError("invalid prompt length")
            reuse = stable or type(prompt) is tuple
            saved = cache.get(id(prompt)) if reuse else None
            if saved is not None and saved[0] is prompt:
                key = saved[1]
            else:
                if not all(map(is_, map(type, prompt), repeat(int))):
                    raise ValueError("expected integer token IDs")
                key = encode_ids(prompt, cfg)
                if reuse:
                    cache[id(prompt)] = (prompt, key)
            _check_limits(cfg, count, stop, cfg.max_seq_len - length + 1)
            ids = key if self.chunked_prefill else decode_ids(key)
            staged[rid] = _Request(ids, count, stop)
        self.pending.update(staged)
    finally:
        self._submitting = False
