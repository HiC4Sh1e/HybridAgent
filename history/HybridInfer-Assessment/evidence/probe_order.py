"""CPU replay of HybridInfer B-01 and B-02.

Run with Python 3.10+, NumPy and CPU PyTorch:
    python -B probe_order.py <HybridInfer root>

The supplied snapshot provides the real infer, prefill control flow, slot
copy, layout and page allocator. Its test doubles replace the model and VM.
No model weights, device access, external service or file writes are needed.
"""
import argparse
import hashlib
import inspect
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.dont_write_bytecode = True
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("root", type=Path)
root = parser.parse_args().root.resolve(strict=True)
sys.path[:0] = [str(root), str(root / "tests")]

import numpy as np
import torch
from test_ds41 import TestPrefix
from test_ds41_pages import Memory
from hybridinfer.backends.ascend950.ds41 import BASE
from hybridinfer.backends.ascend950.ds41_pages import Field, Layout, PagePool
from hybridinfer.backends.ascend950.ds41_runtime import DeepSeekBatch, copy_prefix


def provenance():
    print("CPU simulation only. Observer events are internal, not client delivery.")
    print("root =", root)
    print("Python", sys.version.split()[0], "torch", torch.__version__, "numpy", np.__version__)
    for obj in (TestPrefix, Memory, DeepSeekBatch, copy_prefix, PagePool):
        file = Path(inspect.getfile(inspect.unwrap(obj))).resolve()
        print(file.relative_to(root).as_posix(), "sha256", hashlib.sha256(file.read_bytes()).hexdigest())


def new_worker():
    # Layout from tests/test_ds41_pages.py, test_service_budget_counts_complete_pages_only.
    cap = 1 << 20
    fields, offset = [], 0
    for ratio in (2, 2, 2, 1):
        for width in (1024, 256):
            fields.append(Field(offset, width, ratio))
            offset = fields[-1].end(cap)
    pool = PagePool(Layout(cap, offset, 16 << 20, tuple(fields)), Memory())
    # The fake VM tracks mappings. Distinct tensor addresses suffice for
    # copy_prefix because there are no real attention layers in this probe.
    pool.vm.tensor = lambda address, size: torch.zeros(1)
    pool.preallocate(8, 0.95)
    worker = TestPrefix()._chunk_worker(2, 4096)
    worker.fusion = "none"
    worker._clear_prefixes()
    for lane in worker.lanes:
        lane.stop_pos = cap - 8
        lane.journal.cap = cap
        lane.journal.paged = pool.new(BASE)
        lane.journal.bank = lane.journal.paged.bank
        lane.model.layers = []

        def prefill(ids, *, start_pos, engine=lane):
            end = start_pos + ids.size(1)
            engine.draft.position = engine.model.position = engine.model.hash.position = end
            return ids[:, -1:] + 1

        lane._prefill_tokens = prefill
    return worker, pool


def run_case(label, lengths, limit, keeps):
    worker, pool = new_worker()
    events = {"chunk": 0, "first": 0, "packet": 0}
    cursors = [BASE + n for n in lengths]
    pending = {}

    def observe(kind, index, data):
        if kind in events:
            events[kind] += 1

    def enqueue(step):
        # Same packed control fields as the divergent-acceptance unit test.
        packet = np.zeros((2, 10), dtype=np.int64)
        for j, keep in enumerate(keeps):
            cursors[j] += keep
            packet[j].view("<i4")[:3] = [cursors[j], keep, keep - 1]
            packet[j, 4:] = 3
        pending[step] = packet

    worker.graphs[2, "tp8"] = SimpleNamespace(enqueue=enqueue, read=pending.pop)
    prompts = [[1] * lengths[0], [1 if limit == 1 else 2] * lengths[1]]
    print(f"\n{label} lengths={lengths} max_new_tokens={limit} keeps={keeps}")
    status = "OK"
    try:
        # Only the exception handler in infer needs this no-op synchronization.
        with patch.object(torch, "npu", SimpleNamespace(synchronize=lambda: None), create=True):
            result = worker.infer(dict(token_ids=prompts, max_new_tokens=limit), observer=observe)
        outputs = result["token_ids"]
        print("OK output_lengths", list(map(len, outputs)), "rounds", result["rounds"])
        if limit == 1:
            print("token_ids", outputs)
        if any(len(tokens) != limit for tokens in outputs):
            status = "short_output"
    except MemoryError as exc:
        status = "pool_exhausted" if "KV pool exhausted" in str(exc) else "other_oom"
        print("MemoryError", exc)
    finally:
        print("observer", events, "unread_graph_steps", sorted(pending))
        print("pool_pages", pool.capacity, "slot_pages", [len(s.pages) for s in pool.slots],
              "free_pages", len(pool.free))
        pool.close()
    return status, events["chunk"], events["first"], events["packet"]


if __name__ == "__main__":
    provenance()
    print("Default 8-slot pool, 1,048,576 positions, 16 MiB pages, rate 0.95, two active lanes.")
    print("Each case starts with a fresh pool. B-01 stops at the anchor; no graph is run.")
    cases = [
        ("B-01 short,long", (6144, 786432), 1, (), ("pool_exhausted", 192, 0, 0)),
        ("B-01 long,short", (786432, 6144), 1, (), ("OK", 194, 2, 0)),
        ("B-02 divergent", (655360, 655360), 32768, (1, 6), ("pool_exhausted", 320, 2, 27135)),
        ("B-02 aligned control", (655360, 655360), 32768, (6, 6), ("OK", 320, 2, 5462)),
    ]
    matched = True
    for name, lengths, limit, keeps, expected in cases:
        actual = run_case(name, lengths, limit, keeps)
        if actual != expected:
            print("MISMATCH expected", expected, "observed", actual)
            matched = False
    print("\nAll observations reproduced." if matched else "\nAt least one observation changed.")
    sys.exit(0 if matched else 1)
