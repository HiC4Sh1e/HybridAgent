"""FIFO admission and immediate slot reuse at token boundaries."""
from collections import OrderedDict
from bisect import insort
from dataclasses import dataclass
from itertools import repeat
from operator import is_

from .cache import decode_ids, encode_ids
from .engine import PartialPrefill


@dataclass(frozen=True)
class TokenEvent:
    request_id: int | str
    token_id: int
    finish_reason: str | None
    prefix_hits: int | None


@dataclass
class _Request:
    ids: list[int] | bytes
    remaining: int
    stop: int | None
    hits: int | None = None


def _check_limits(cfg, remaining, stop, available):
    if type(remaining) is not int or not 0 < remaining <= available:
        raise ValueError("invalid output length")
    if stop is not None and (type(stop) is not int or not 0 <= stop < cfg.vocab_size):
        raise ValueError("invalid EOS")


def _pending_request(cfg, token_ids, remaining, stop, chunked):
    key = encode_ids(token_ids, cfg)
    _check_limits(cfg, remaining, stop, cfg.max_seq_len - len(key) // 4 + 1)
    return _Request(key if chunked else decode_ids(key), remaining, stop)


class ContinuousBatcher:
    """Exclusive owner of an engine's active rows during a scheduling session."""
    def __init__(self, engine, *, chunked_prefill=False):
        if engine.active_ids:
            raise ValueError("attach to an idle engine")
        if type(chunked_prefill) is not bool:
            raise ValueError("chunked_prefill must be a boolean")
        self._submitting = False
        self.engine = engine
        self.chunked_prefill = chunked_prefill
        self._partial = None
        self.pending = OrderedDict()
        self.running = {}

    @property
    def busy(self):
        return bool(self.pending or self.running)

    def submit(self, request_id, token_ids, max_new_tokens=1, eos_token_id=None):
        if self._submitting:
            raise RuntimeError("write during group submission")
        if type(request_id) not in (int,str):
            raise TypeError("request ID must be an integer or string")
        if request_id in self.pending or request_id in self.running:
            raise ValueError("duplicate request ID")
        self.pending[request_id] = _pending_request(
            self.engine.config, token_ids, max_new_tokens, eos_token_id, self.chunked_prefill)

    def submit_group(self, rows, *, route=None):
        """Validate an iterable before publishing any new requests. No reentrant writes."""
        if self._submitting:
            raise RuntimeError("recursive group submission")
        self._submitting = True
        try:
            cfg = self.engine.config
            staged = {}
            stable = (type(rows) is list or type(rows) is tuple) and all(
                type(row) is tuple and len(row) == 4 for row in rows)
            previous = None
            cache = None
            if stable and route is not None:
                different = len(rows) >= 2 and rows[0][1] is not rows[1][1]
                if route.select(different) == "Y":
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
                # Iterators can mutate an earlier prompt before yielding the next row.
                if cache is not None:
                    found = cache.get(id(prompt))
                    reuse = found is not None and found[0] is prompt
                    if reuse:
                        key = found[1]
                else:
                    reuse = stable and prompt is previous
                if not reuse:
                    if not all(map(is_, map(type, prompt), repeat(int))):
                        raise ValueError("expected integer token IDs")
                    key = encode_ids(prompt, cfg)
                    if cache is not None:
                        cache[id(prompt)] = (prompt, key)
                    else:
                        previous = prompt
                _check_limits(cfg, count, stop, cfg.max_seq_len - length + 1)
                ids = key if self.chunked_prefill else decode_ids(key)
                staged[rid] = _Request(ids, count, stop)
            self.pending.update(staged)
        finally:
            self._submitting = False

    def cancel(self, request_id):
        if self._submitting:
            raise RuntimeError("write during group submission")
        if type(request_id) is not int and type(request_id) is not str:
            raise TypeError("request ID must be an integer or string")
        return self._cancel_checked(request_id)

    def _cancel_checked(self, request_id):
        if request_id in self.pending:
            if self._partial is not None and request_id == next(iter(self.pending)):
                self._partial = None
            del self.pending[request_id]
            return True
        if request_id in self.running:
            self.engine.release(request_id)
            del self.running[request_id]
            return True
        return False

    def cancel_many(self, request_ids):
        """Cancel in order after validating every ID. Only input failures are atomic."""
        if self._submitting:
            raise RuntimeError("write during group submission")
        if type(request_ids) is not list and type(request_ids) is not tuple:
            request_ids = [rid for rid in request_ids]
        for rid in request_ids:
            if type(rid) is not int and type(rid) is not str:
                raise TypeError("request ID must be an integer or string")
        if len(request_ids) == 1:
            return [self._cancel_checked(request_ids[0])]
        pop = self.pending.pop
        if self._partial is None and not self.running:
            return [pop(rid, None) is not None for rid in request_ids]
        head = next(iter(self.pending)) if self._partial is not None else None
        result = []
        for rid in request_ids:
            if pop(rid, None) is not None:
                if rid == head:
                    self._partial = None
                result.append(True)
            elif rid in self.running:
                self.engine.release(rid)
                del self.running[rid]
                result.append(True)
            else:
                result.append(False)
        return result

    def _check_ownership(self):
        if tuple(self.running) != self.engine.active_ids:
            raise RuntimeError("active rows changed outside the scheduler")

    def export_state(self):
        """Snapshot at a token boundary, after delivering the previous events."""
        from .snapshot import pack_page
        self._check_ownership()
        # Arrays retain FIFO order and distinguish integer IDs from strings.
        state = dict(
            version=2 if self.chunked_prefill else 1,
            engine=self.engine.export_state(),
            pending=[dict(id=key, token_ids=decode_ids(req.ids) if self.chunked_prefill else req.ids.copy(),
                          remaining=req.remaining,
                          eos_token_id=req.stop) for key, req in self.pending.items()],
            running=[dict(id=key, remaining=req.remaining, eos_token_id=req.stop,
                          prefix_hits=req.hits) for key, req in self.running.items()])

        if self.chunked_prefill:
            state["prefill_chunk"] = self.engine.config.prefill_chunk
            p = self._partial
            state["partial"] = (None if p is None else
                                dict(id=next(iter(self.pending)), offset=p.offset, hits=p.hits,
                                     page=pack_page(p.state)))
        return state

    def import_state(self, state, *, route=None, migrating=False):
        """Validate both queues and staged KV before replacing any live objects."""
        if self._submitting:
            raise RuntimeError("write during group submission")
        from .snapshot import prepare_state, unpack_page

        self._check_ownership()
        cfg = self.engine.config
        pending, running, partial = OrderedDict(), {}, None
        try:
            if (type(state["version"]) is not int
                    or state["version"] != (2 if self.chunked_prefill else 1)
                    or not isinstance(state["pending"], list)
                    or not isinstance(state["running"], list)):
                raise ValueError("invalid scheduler restart format")
            for row in state["pending"]:
                key = row["id"]
                if type(key) not in (int, str) or key in pending:
                    raise ValueError("invalid pending request ID")
                if not isinstance(row["token_ids"], list):
                    raise ValueError("expected pending tokens")
                pending[key] = _pending_request(
                    cfg, row["token_ids"], row["remaining"], row["eos_token_id"], self.chunked_prefill)
            staged = prepare_state(self.engine, state["engine"], route=route, migrating=migrating)
            for row in state["running"]:
                key = row["id"]
                if (type(key) not in (int, str) or key not in staged.active
                        or key in pending or key in running):
                    raise ValueError("invalid running request ID")
                cur = staged.active[key]
                remaining, stop, hits = row["remaining"], row["eos_token_id"], row["prefix_hits"]
                _check_limits(cfg, remaining, stop, cfg.max_seq_len - cur.length + int(cur.fresh))
                if cur.fresh:
                    if type(hits) is not int or not 0 <= hits <= cur.length:
                        raise ValueError("invalid first-token hit count")
                elif hits is not None:
                    raise ValueError("prefix hits already delivered")
                running[key] = _Request([], remaining, stop, hits)
            if tuple(running) != tuple(staged.active):
                raise ValueError("running order differs from engine rows")
            if self.chunked_prefill:
                if (type(state["prefill_chunk"]) is not int
                        or state["prefill_chunk"] != cfg.prefill_chunk):
                    raise ValueError("prefill budget changed")
                p = state["partial"]
                if p is not None:
                    offset, hits = p["offset"], p["hits"]
                    if (not pending or type(p["id"]) not in (int, str)
                            or p["id"] != next(iter(pending)) or len(running) >= cfg.max_batch_size
                            or type(offset) is not int or type(hits) is not int
                            or not 0 <= hits < offset < len(pending[p["id"]].ids) // 4):
                        raise ValueError("invalid pending prefill position")
                    page = unpack_page(p["page"], staged.pages.data[0]).to(self.engine.device)
                    partial = PartialPrefill(offset, hits, page)
        except (AttributeError, KeyError, TypeError, OverflowError) as error:
            raise ValueError("malformed scheduler snapshot") from error
        staged.install(self.engine)
        self.pending, self.running = pending, running
        self._partial = partial

    def _prefill_tick(self, free):
        # Charge only new tokens. A partial FIFO head owns no decode slot and
        # produces no token until its last chunk has completed.
        budget = self.engine.config.prefill_chunk
        while free and self.pending:
            key = next(iter(self.pending))
            req = self.pending[key]
            # An exact hit can still join this step after the last compute token.
            result = self.engine._admit_chunk(key, req.ids, self._partial, budget)
            if result is None:
                break
            self._partial, hits, used = result
            budget -= used
            if self._partial is not None:
                break
            req.hits = hits
            req.ids = []
            self.running[key] = self.pending.pop(key)
            free -= 1

    def tick(self):
        if self._submitting:
            raise RuntimeError("write during group submission")
        self._check_ownership()
        free = self.engine.config.max_batch_size - len(self.running)
        if self.chunked_prefill:
            self._prefill_tick(free)
        elif self.pending and free:
            from itertools import islice
            keys = list(islice(self.pending, free))
            hits = self.engine.admit([self.pending[k].ids for k in keys], keys)
            for k,n in zip(keys,hits):
                req = self.pending.pop(k)
                req.hits = n
                req.ids.clear()
                self.running[k] = req
        if not self.running:
            return []
        events = []
        for key, token in zip(self.engine.active_ids, self.engine.step()):
            req = self.running[key]
            req.remaining -= 1
            reason = "eos" if token == req.stop else "length" if req.remaining == 0 else None
            events.append(TokenEvent(key,token,reason,req.hits))
            req.hits = None
            if reason:
                self.cancel(key)
        return events


def plan_wave(costs, slots, budget, *, route=None):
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
    indices = range(1, n)
    if route is not None and route.select(n >= 2048) == "Y":
        # A later equal-cost row has k earlier interchangeable candidates.
        seen = {}
        keep = []
        for i in indices:
            price = costs[i]
            if price > remaining:
                continue
            count = seen.get(price, 0)
            if count < k:
                keep.append(i)
                seen[price] = count + 1
        indices = keep
    cheapest = []
    for i in indices:
        item = (costs[i], i)
        if len(cheapest) < k or item < cheapest[-1]:
            insort(cheapest, item)
            if len(cheapest) > k:
                cheapest.pop()
    total = sum(x for x, i in cheapest)
    while total > remaining:
        total -= cheapest.pop()[0]
    # The witness contains the cheapest feasible completion of the current prefix.
    for i in indices:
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
