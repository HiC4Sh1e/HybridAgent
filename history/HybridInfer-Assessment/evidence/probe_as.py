"""Read-only host probes for the DS41/A950 route. No model, HCCL, network or disk snapshots."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from pathlib import Path
import gzip
import io
import json
import sys
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import numpy as np
import torch

root = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[2] / "work/stock-1k-26/HybridInfer"
sys.path[:0] = [str(root), str(root / "tests")]
from test_ds41 import TestPrefix, engine
from hybridinfer.backends.ascend950 import ds41 as ds
from hybridinfer import ds41_guard as guard


def show(label, **data):
    print(label, json.dumps(data, ensure_ascii=False, sort_keys=True))


def result(fn):
    try:
        return fn()
    except (ValueError, RuntimeError, KeyError, MemoryError, FileNotFoundError) as exc:
        return type(exc).__name__ + ": " + str(exc)


def worker(b=1):
    w = TestPrefix()._chunk_worker(b)
    w._clear_prefixes()
    return w


def lifecycle():
    # This is the target host code with the project's CPU engine fixture.
    w = worker()
    abandoned = w.prepare_chunks([[11] * 132])
    first = next(abandoned)
    new = w.infer(dict(token_ids=[21, 22], max_new_tokens=1))
    stale = result(lambda: next(abandoned))
    assert new["token_ids"] == [23] and "stale" in stale
    show("C1", early=first.processed, replacement=new, stale=stale)
    w.pin([1, 2])
    invalid = result(lambda: w.infer(dict(token_ids=[7, 8], plan="absent")))
    assert "plan was not captured" in invalid and not w.cache.tokens
    show("C2", invalid=invalid, previous_prefix=[1, 2], after=list(w.cache.tokens),
         prefilled_anchor=int(w.starts[0][1].item()),
         bad_limit=result(lambda: w.infer(dict(token_ids=[1], max_new_tokens=0))),
         missing_input=result(lambda: w.infer({})))
    # Uninstall and reinstall exactly the same synthetic prefix.
    with patch.object(ds.PrefixKV, "load", lambda bank, path, ids: bank.extend(ids)):
        old = w.load_prefixes([("A", [3, 4])])
        w.unpin()
        req = dict(prefix_ids=old, suffix_ids=[7, 8], max_new_tokens=1)
        while_empty = result(lambda: w.infer(req))
        new = w.load_prefixes([("B", [3, 4])])
        reused = w.infer(req)
        assert old == new and reused["cache_hits"] == [2] and "stale" in while_empty
        show("C3", after_unpin=while_empty, same_handle=(old == new), after_reinstall=reused)


def packets():
    def call(kind):
        w = worker()
        e = w.engine
        e.reducer.check = Mock()
        graph = w.graphs[1, "tp8"] = Mock()
        records = []
        def read(step):
            if kind == "timeout":
                raise RuntimeError("simulated device read timeout")
            pk = np.zeros((1, 10), dtype="<i8")
            pk[0].view("<i4")[:3] = [1026 + step + 1, 1, int(kind == "bad_ctrl")]
            pk[0, 4:6] = [300 if kind == "bad_id" else 127, 73]
            return pk
        graph.read.side_effect = read
        def observe(tag, index, data):
            if tag == "packet":
                records.append([index, *data[0, 4:6].tolist()])
                if kind == "abort":
                    raise RuntimeError("observer abort")
                if kind == "mutate":
                    data[0, 4] = 42
        limit = 10 if kind in ("abort", "timeout", "bad_ctrl", "eos") else 2
        response = result(lambda: w.infer(dict(token_ids=[1, 2], max_new_tokens=limit), observer=observe))
        return dict(response=response, observer=records, submitted=graph.enqueue.call_count,
                    read_calls=graph.read.call_count, reducer_checks=e.reducer.check.call_count,
                    healthy=w.health())
    data = {kind: call(kind) for kind in ("eos", "abort", "timeout", "bad_ctrl", "bad_id", "mutate")}
    assert data["eos"]["response"]["token_ids"] == [3] and data["eos"]["read_calls"] == 2
    assert data["abort"]["submitted"] == 2 and data["abort"]["read_calls"] == 1
    assert data["timeout"]["healthy"] and data["bad_ctrl"]["healthy"]
    assert data["bad_id"]["response"]["token_ids"] == [3, 300]
    assert data["mutate"]["response"]["token_ids"] == [3, 42]
    for kind, row in data.items():
        show("P-" + kind, **row)


def paused():
    for where in ["read", "observer"]:
        w = worker()
        ready, release = Event(), Event()
        def pause():
            ready.set()
            if not release.wait(5):
                raise RuntimeError("probe watchdog")
        graph = w.graphs[1, "tp8"] = Mock()
        def read(step):
            if where == "read":
                pause()
            pk = np.zeros((1, 10), dtype="<i8")
            pk[0].view("<i4")[:3] = [1027, 1, 0]
            pk[0, 4] = 5
            return pk
        def observe(tag, index, data):
            if tag == "packet" and where == "observer":
                pause()
        graph.read.side_effect = read
        with ThreadPoolExecutor(max_workers=1) as pool:
            call = pool.submit(w.infer, dict(token_ids=[1, 2], max_new_tokens=2), observer=observe)
            try:
                assert ready.wait(5)
                healthy, finished = w.health(), call.done()
            finally:
                release.set()
            response = call.result(timeout=5)
        assert healthy and not finished and response["token_ids"] == [3, 5]
        show("F-" + where, healthy_while_paused=healthy, finished_while_paused=finished,
             after_manual_resume=response["token_ids"])


def diagnostics():
    # The capture check uses a fixed base anchor and is a diagnostic, not live traffic.
    e = engine()
    e.base_anchor = torch.tensor(4)
    e._seed_graph_state = Mock()
    e.reducer = Mock()
    e.g_out_pkt = torch.tensor([0, 0, 0, 0, 71, 72, 73, 74, 75, 76])
    class Out:
        def __truediv__(self, name):
            self.name = name
            return self
        def open(self, mode):
            return self
        def __enter__(self):
            self.stream = io.StringIO()
            return self.stream
        def __exit__(self, *args):
            self.text = self.stream.getvalue()
    bench = NS(OUT=Out(), record=Mock())
    with patch.object(guard, "sync"), patch.object(guard, "_finite", return_value=["marker"]), \
            patch.object(guard, "_agree", return_value=1):
        failure = result(lambda: guard.probe(bench, [e], Mock(), "synthetic"))
    packet = json.loads(bench.OUT.text)["packet"][0]
    assert packet[-6:] == [71, 72, 73, 74, 75, 76]
    show("D", simulated_path=bench.OUT.name, diagnostic_packet=packet, failure=failure)


def snapshots():
    # Snapshot metadata and payloads remain entirely in memory.
    class File:
        files = {}
        def __init__(self, path):
            self.path = Path(path)
            self.name = self.path.name
        def __truediv__(self, name):
            return File(self.path / name)
        def with_suffix(self, ext):
            return File(self.path.with_suffix(ext))
        def replace(self, target):
            self.files[target.path] = self.files.pop(self.path)
        def mkdir(self, **kw):
            pass
        def write_text(self, data, **kw):
            self.files[self.path] = data
        def read_text(self, **kw):
            return self.files[self.path]
        def read_bytes(self):
            return self.files[self.path]
        def glob(self, pat):
            return [self / "weights.safetensors"]
        def stat(self):
            return NS(st_size=len(self.read_bytes()), st_mtime_ns=100)
    save, load = torch.save, torch.load
    def store(payload, f):
        buf = io.BytesIO()
        save(payload, buf)
        File.files[f.path] = buf.getvalue()
    def retrieve(f, **kw):
        if f.path not in File.files:
            raise FileNotFoundError(f.name)
        return load(io.BytesIO(File.files[f.path]), **kw)
    with patch.object(ds, "Path", File), patch.object(ds, "sync"), \
            patch.object(torch, "save", store), patch.object(torch, "load", retrieve):
        File.files.update({Path("model") / name: b"{}" for name in ["tokenizer.json", "inference/config.json"]})
        weight = Path("model/weights.safetensors")
        File.files[weight] = b"seed_A"
        a = ds.model_identity("model")
        File.files[weight] = b"seed_B"
        b = ds.model_identity("model")
        File.files[weight] = b"seed_B2"
        c = ds.model_identity("model")
        assert a == b != c
        show("K1", same_size_mtime_changed_content=a == b, changed_size_detected=b != c)
        def bank(rank):
            e = engine()
            e.rank = rank
            return ds.PrefixKV(e, a)
        ids = [5, 6]
        for label, marker in [("old", 17), ("new", 27)]:
            for rank in range(8):
                k = bank(rank)
                k.extend(ids)
                k.pin(ids, torch.tensor([[marker]]))
                k.store(label)
        def recover():
            def one(rank):
                k = bank(rank)
                k.load("new", ids)
                return int(k.anchor.item())
            return [result(lambda: one(i)) for i in range(8)]
        current = recover()
        File.files[Path("new/prefix-7.pt")] = File.files[Path("old/prefix-7.pt")]
        mixed = recover()
        del File.files[Path("new/prefix-7.pt")]
        missing = recover()
        assert current == [27]*8 and mixed == [27]*7+[17] and "FileNotFoundError" in missing[-1]
        show("K2", current=current, mixed=mixed, missing=missing,
             same_receipt=File.files[Path("new/ready.json")] == File.files[Path("old/ready.json")])


def capacity():
    # Stop before any allocation/prefill. Observe whether the actual input gate is passed.
    for b, cap, limit in [(1, 526336, 1024), (1, 1 << 20, 32768), (2, 1 << 20, 32768),
                          (4, 1 << 20, 32768), (8, 1 << 20, 32768)]:
        w = worker(b)
        w.engine.journal.cap = cap
        w._admit_paged = Mock(side_effect=RuntimeError("passed input gate"))
        n = cap - 1024 - 8 - (limit + 4 if b == 1 else 6 * (limit-1))
        def test(length):
            return result(lambda: w.infer(dict(token_ids=[[1]*length] * b, max_new_tokens=limit)))
        observations = [test(n+i) for i in [-1, 0, 1]]
        assert all("passed input gate" in t for t in observations[:2]) and "exceeds" in observations[2]
        show("L", b=b, capacity=cap, limit=limit, user_boundary=n, minus_at_plus=observations,
             user_512K=test(524288) if cap==526336 else "see bound")


def archive():
    def rows(name):
        with gzip.open(root / "benchmarks" / (name + ".jsonl.gz")) as f:
            return [json.loads(i) for i in f]
    orders = rows("ds41-order-optimized")
    target = next(x for x in orders if x.get("length")==65536 and x["suffix"]==128)
    show("H1", arms=orders[0]["order"], runs=len(target["kept"]), outputs=len(set(target["output_digests"])),
         leading_kept=[v[0] for v in target["kept"]], scenarios=len(orders)-2)
    service = rows("ds41-pool-service")
    replays = [x for x in service if x["event"]=="service_replay"]
    show("H2", events=Counter(x["event"] for x in service), phases=Counter(x["phase"] for x in replays),
         bad_ranks=sum(x["bad_ranks"] for x in replays), failure=service[1],
         ready_ms=service[0]["ms"], closed_ms=service[-1]["end"], closed=service[-1]["kv"])


if __name__ == "__main__":
    show("env", python=sys.version.split()[0], torch=torch.__version__, numpy=np.__version__)
    lifecycle()
    packets()
    paused()
    diagnostics()
    snapshots()
    capacity()
    archive()
    print("All probe observations reproduced (including expected failures).")
