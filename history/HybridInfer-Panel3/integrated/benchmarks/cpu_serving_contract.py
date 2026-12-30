"""Exercise the public CPU service contract. Run with PYTHONPATH set to this checkout."""
import argparse
import hashlib
import json
import statistics
import time

import torch

from hybridinfer import ContinuousBatcher, Engine, EngineConfig


def run_trace(api, state, prompts, gold, count):
    """Time from each submit until delivery after tick. Validate outside the timed interval."""
    engine = api.Engine(api.EngineConfig(prefill_chunk=64, max_batch_size=8), packed_decode=True)
    try:
        queue = api.ContinuousBatcher(engine, chunked_prefill=True)
        queue.import_state(state)
        arrivals, trace = [], []
        for rid, row in enumerate(prompts):
            arrivals.append(time.perf_counter_ns())
            queue.submit(rid, row, max_new_tokens=count)
        while queue.busy:
            events = queue.tick()
            trace.append((time.perf_counter_ns(), events))
        times, ids = [[] for _ in prompts], [[] for _ in prompts]
        first_ticks = [None] * len(prompts)
        for tick, (timestamp, events) in enumerate(trace):
            for event in events:
                rid = event.request_id
                if not times[rid]:
                    if event.prefix_hits != 16384:
                        raise AssertionError("prefix lost")
                    first_ticks[rid] = tick
                times[rid].append(timestamp)
                ids[rid].append(event.token_id)
                if event.finish_reason != ("length" if len(ids[rid]) == count else None):
                    raise AssertionError("wrong stop event")
        if ids != gold or not engine.health() or engine.stats()["kv_references"] != 1:
            raise AssertionError("output or page mismatch")
        spans = [(ts[-1] - ts[0]) / 1e6 / (len(ts) - 1) for ts in times]
        first_ms = [(ts[0] - arrival) / 1e6 for ts, arrival in zip(times, arrivals)]
        elapsed = (trace[-1][0] - arrivals[0]) / 1e6
        gaps = sorted(b - a for ts in times for a, b in zip(ts, ts[1:]))
        tails = {f"gap_p{q}_ms": gaps[(len(gaps) * q + 99) // 100 - 1] / 1e6
                 for q in (50, 90, 99)}
        return dict(first_ticks=first_ticks, first_ms=first_ms, ttft_ms=statistics.mean(first_ms),
                    tpot_ms=statistics.mean(spans), itl_ms=statistics.mean(spans),
                    max_gap_ms=gaps[-1] / 1e6, **tails,
                    elapsed_ms=elapsed, throughput=count*len(prompts)*1000/elapsed,
                    digest=hashlib.sha256(b"".join(bytes(row) for row in ids)).hexdigest())
    finally:
        engine.close()


def prepare(count):
    engine = Engine(EngineConfig(prefill_chunk=64, max_batch_size=8))
    try:
        prefix = [2, 5, 1, 7] * 4096
        engine.prime(prefix)
        state = ContinuousBatcher(engine, chunked_prefill=True).export_state()
        prompts = [prefix + [i + 3] * tail for i, tail in enumerate((64, 0, 0, 0, 65, 0, 32, 0))]
        expected = []
        for prompt in prompts:
            engine.admit([prompt], [0])
            expected.append(engine.decode(count)[0])
            engine.reset()
        return state, prompts, expected
    finally:
        engine.close()


if __name__ == "__main__":
    import hybridinfer

    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    source = prepare(1024)
    for n in range(args.runs + 1):
        print(json.dumps(dict(warmup=(n == 0), **run_trace(hybridinfer, *source, 1024))))
