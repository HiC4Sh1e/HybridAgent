"""Offline CPU streaming check. Use prepare() once, then run(policy) serially."""
from hashlib import sha256
from math import ceil
from pathlib import Path
import sys
from time import perf_counter_ns

import torch

_SOURCE = Path(__file__).resolve().parent / "source"
sys.path.insert(0, str(_SOURCE))
try:
    import hybridinfer
    if Path(hybridinfer.__file__).resolve() != _SOURCE / "hybridinfer" / "__init__.py":
        raise ImportError("streambench requires the adjacent source/hybridinfer package")
    from hybridinfer import ContinuousBatcher, Engine, EngineConfig
finally:
    sys.path.pop(0)


ARRIVALS = (0, 64, 127, 255, 384, 640, 960)  # before tick, zero-based
TAILS = (0, 1537, 31, 257, 0, 1025, 129)
PREFIX = 32768
OUTPUT = 1024
TOTAL = OUTPUT * len(ARRIVALS)
_OPTIONS = {"packed": ("on", "off"), "batch": ("2", "4"),
            "chunk": ("128", "512", "1024", "blocking")}


def _check(ok, message):
    if not ok:
        raise RuntimeError(message)


def _config(batch, chunk):
    return EngineConfig(device="cpu", dtype="float32", seed=41, max_batch_size=batch,
                        prefill_chunk=chunk)


def _gaps(values):
    ordered = sorted(values)
    return dict(itl_ms=sum(ordered) / len(ordered), max_gap_ms=ordered[-1],
                itl_samples=len(ordered),
                **{f"itl_p{q}_ms": ordered[ceil(len(ordered) * q / 100) - 1]
                   for q in (50, 95, 99)})


def _schedule(batch, budget):
    # For this trace each admission starts on a separate tick, after all
    # preceding tails have completed. A free slot is reused on the next tick.
    first, prefill = [], {}
    for rid, (arrival, tail) in enumerate(zip(ARRIVALS, TAILS)):
        start = max(arrival, first[rid - batch] + OUTPUT if rid >= batch else 0)
        _check(not first or start > first[-1], "overlapping admission in trace")
        end = start
        if budget and tail:
            end += (tail - 1) // budget
        first.append(end)
        for tick in range(start, end + 1):
            work = min(tail, budget) if budget else tail
            prefill[tick] = work
            tail -= work
    return first, prefill


class _Verifier:
    def __init__(self):
        prefix = [1, 2, 3, 4] * (PREFIX // 4)
        self.prompts = [prefix + [10 + i] * n for i, n in enumerate(TAILS)]
        self.expected = []
        ref = Engine(_config(1, 1024), packed_decode=False)
        try:
            _check(ref.prime(prefix) == PREFIX and ref.stats()["prime_tokens"] == PREFIX,
                   "reference prime failed")
            self.snapshot = ref.export_state()
            for ids in self.prompts:
                _check(ref.prefill([ids]) == [PREFIX], "reference hit count mismatch")
                row, = ref.decode(OUTPUT)
                _check(len(row) == OUTPUT, "incomplete singleton reference")
                self.expected.append(row)
                ref.reset()
            _check(ref.health() and ref.stats()["sampled_tokens"] == TOTAL,
                   "invalid singleton reference")
        finally:
            ref.close()

    def run(self, policy):
        if (not isinstance(policy, dict) or policy.keys() != _OPTIONS.keys()
                or any(policy[k] not in choices for k, choices in _OPTIONS.items())):
            raise ValueError(f"expected one selection per option in {_OPTIONS!r}")
        batch = int(policy["batch"])
        packed = policy["packed"] == "on"
        budget = None if policy["chunk"] == "blocking" else int(policy["chunk"])
        first, prefill = _schedule(batch, budget)
        _check(torch.get_num_threads() == 1, "expected one CPU thread")
        engine = Engine(_config(batch, budget or 1024), packed_decode=packed)
        try:
            engine.import_state(self.snapshot)
            queue = ContinuousBatcher(engine, chunked_prefill=budget is not None)
            _check(engine.health() and engine.stats()["prefixes"] == 1, "invalid initial KV")
            submissions, trace = [], []
            # Only request submission, streaming and trace capture are timed.
            # All rows emitted by a single tick share a host delivery time.
            for tick in range(first[-1] + OUTPUT):
                rid = len(submissions)
                if rid < len(ARRIVALS) and ARRIVALS[rid] == tick:
                    submissions.append(perf_counter_ns())
                    queue.submit(rid, self.prompts[rid], max_new_tokens=OUTPUT)
                events = queue.tick()
                now = perf_counter_ns()
                trace.append((now, events, engine.active_ids, engine.stats()["prefill_tokens"]))
                if not queue.busy and len(submissions) == len(ARRIVALS):
                    break
            elapsed_ms = (trace[-1][0] - submissions[0]) / 1e6
            _check(not queue.busy and not engine.active_ids and engine.health(),
                   "failed to drain the queue on schedule")
            _check(len(trace) == first[-1] + OUTPUT, "incorrect number of ticks")
            stats = engine.stats()
            result = self._verify(trace, submissions, first, prefill, stats, batch, packed)
            _check(engine.export_state() == self.snapshot, "prefix or cursor state changed")
            result["throughput_tps"] = TOTAL * 1000 / elapsed_ms
        finally:
            engine.close()
        closed = engine.stats()
        _check(not engine.health() and not closed["kv_references"]
               and closed["free_pages"] == closed["kv_pages"], "KV leak after close")
        return elapsed_ms, result

    def _verify(self, trace, submissions, first, prefill, stats, batch, packed):
        deliveries = [[] for _ in first]
        observed = [bytearray() for _ in first]
        work = batches = reuses = flushes = peak = 0
        previous = ()
        for tick, (now, events, active, used) in enumerate(trace):
            work += prefill.get(tick, 0)
            _check(used == work, f"tick {tick} prefill {used} != {work}")
            ids = tuple(i for i, start in enumerate(first) if start <= tick < start + OUTPUT)
            _check(tuple(e.request_id for e in events) == ids, f"tick {tick} FIFO mismatch")
            _check(active == tuple(i for i in ids if tick < first[i] + OUTPUT - 1),
                   f"tick {tick} active row mismatch")
            peak = max(peak, len(ids))
            # Decode advances only existing rows. Each contiguous group of
            # identical rows has one eventual flush when packing is enabled.
            decoding = tuple(i for i in ids if tick > first[i])
            if decoding:
                batches += 1
                if packed:
                    reuses += int(decoding == previous)
                    flushes += int(decoding != previous)
            previous = decoding
            for event in events:
                rid = event.request_id
                pos = len(deliveries[rid])
                token = self.expected[rid][pos]
                _check(type(event.token_id) is int and event.token_id == token,
                       f"tick {tick} request {rid} token[{pos}]={event.token_id} "
                       f"expected singleton {token}, active delivery IDs {ids}")
                _check(event.prefix_hits == (PREFIX if not pos else None)
                       and event.finish_reason == ("length" if pos == OUTPUT - 1 else None),
                       f"request {rid} invalid event metadata at position {pos}")
                observed[rid].append(event.token_id)
                deliveries[rid].append(now)
        expected = dict(prime_tokens=0, prefill_tokens=sum(TAILS), prefix_hits=PREFIX * len(first),
                        sampled_tokens=TOTAL, decode_tokens=TOTAL - len(first),
                        decode_batches=batches, packed_reuses=reuses, packed_flushes=flushes,
                        active=0, prefixes=1, prefix_evictions=0, kv_references=1,
                        private_writes=TAILS.count(0), kv_pages=batch + 8, kv_page_bytes=16384,
                        free_pages=stats["kv_pages"] - 1,
                        backend="cpu", dtype="torch.float32")
        for key, value in expected.items():
            _check(stats[key] == value, f"{key}={stats[key]!r}, expected {value!r}")
        _check(peak == batch, "peak batch size mismatch")
        rows, gaps = [], []
        for rid, times in enumerate(deliveries):
            _check(len(times) == OUTPUT, f"incomplete request {rid}")
            intervals = [(b - a) / 1e6 for a, b in zip(times, times[1:])]
            gaps.extend(intervals)
            size = len(self.prompts[rid])
            rows.append(dict(request_id=rid, submit_tick=ARRIVALS[rid], first_tick=first[rid],
                             input_tokens=size, output_tokens=len(times), prefix_hits=PREFIX,
                             prefix_hit_rate=PREFIX / size, ttft_ms=(times[0] - submissions[rid]) / 1e6,
                             tpot_ms=(times[-1] - times[0]) / 1e6 / (OUTPUT - 1), **_gaps(intervals)))
        return dict(passed=True, checked_tokens=TOTAL,
                    output_digest=sha256(b"".join(observed)).hexdigest(),
                    ticks=len(trace), peak_rows=peak, engine_stats=stats, requests=rows,
                    prefix_hit_rate=stats["prefix_hits"] / sum(map(len, self.prompts)),
                    min_prefix_hit_rate=min(row["prefix_hit_rate"] for row in rows),
                    ttft_ms=sum(row["ttft_ms"] for row in rows) / len(rows),
                    max_ttft_ms=max(row["ttft_ms"] for row in rows),
                    tpot_ms=sum(row["tpot_ms"] for row in rows) / len(rows), **_gaps(gaps))


def prepare():
    """Build one shared prime snapshot and seven independent B1 outputs on CPU."""
    torch.set_num_threads(1)
    return _Verifier()
