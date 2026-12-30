"""Supplemental CPU ablations under checks/review123.md. No changes to sealed A/B runs.

Run with py -3.10 -B ablate_branch.py after the integrated engine regressions.
"""
import gc
import hashlib
import inspect
from itertools import repeat
import json
from operator import is_
from pathlib import Path
import sys
from textwrap import dedent
import time


ROOT = Path(__file__).resolve().parent
BRANCH = ROOT / "integrated"
WEIGHTS = [0.1, 0.2, 0.3, 0.4]
PAIRS, WARM, REPEATS, DRAWS, SEED = 24, 2, 3, 3000, 41023


def disabled(api, source):
    """Edit a copy of just the integrated function. Stop on unexpected source."""
    def replace(old, new=""):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f"unexpected {api} source at {old[:60]!r}")
        source = source.replace(old, new)

    def span(start, end, new=""):
        if source.count(start) != 1 or source.count(end) != 1:
            raise ValueError(f"unexpected {api} boundaries")
        replace(source[source.index(start):source.index(end, source.index(start))], new)

    if api == "invalidate":
        span("    first = roots[0]\n", "    for key in removed:\n",
             "    prefix = tuple(roots)\n"
             "    removed = [key for key in entries if key.startswith(prefix)]\n")
    elif api == "submit_group":
        # Keep the same input shape check and reentrancy guards in both arms.
        replace("        previous = None\n")
        replace("            if not stable or prompt is not previous:\n"
                "                if not all(map(is_, map(type, prompt), repeat(int))):\n"
                '                    raise ValueError("expected integer token IDs")\n'
                "                key = encode_ids(prompt, cfg)\n"
                "                previous = prompt\n",
                "            if not all(map(is_, map(type, prompt), repeat(int))):\n"
                '                raise ValueError("expected integer token IDs")\n'
                "            key = encode_ids(prompt, cfg)\n")
    elif api == "load_pages":
        replace("    reps = []\n    start = 0\n")
        span("        count = len(reps)\n", "        raw = b64decode(text, validate=True)\n")
        replace("        if count < 8:\n"
                "            reps.append((text, i))\n"
                "            start = count + 1\n")
    else:
        raise ValueError(api)
    return source


def arms(fn):
    path = Path(inspect.getfile(fn)).resolve()
    if path.parent != BRANCH / "hybridinfer/core":
        raise RuntimeError(f"unexpected implementation {path}")
    source = dedent(inspect.getsource(fn))
    edited = disabled(fn.__name__, source)
    ns = {}
    exec(compile(edited, f"<off:{fn.__name__}>", "exec"), fn.__globals__, ns)
    return {"on": fn, "off": ns[fn.__name__]}, edited


def anchor():
    """Joint type check and encode probe in the same time window, using integrated imports."""
    from hybridinfer import EngineConfig
    from hybridinfer.core.cache import encode_ids

    cfg = EngineConfig()
    cases = [([23]*64, 1, 128), ((23,)*1024, 1, 16),
             ([23]*4096, 8, 1), ([23]*16384, 1, 2)]

    def measure():
        costs = []
        for ids, copies, count in cases:
            t = time.perf_counter_ns()
            for _ in range(copies * count):
                assert all(map(is_, map(type, ids), repeat(int)))
                encode_ids(ids, cfg)
            costs.append((time.perf_counter_ns() - t) / 1000 / count)
        return sum(i*x/10 for i, x in enumerate(costs, 1)), costs

    return measure


def verify_inputs(harness, measure, ops):
    """Check all timed inputs outside the clock without rewriting prepare_state."""
    env = inspect.getclosurevars(measure).nonlocals
    if harness.API == "invalidate":
        for src, roots in env["cases"]:
            expected = [k for k in src if k.startswith(tuple(roots))]
            for op in ops.values():
                q = harness.store(src)
                assert op(q, roots.copy()) == expected
                assert list(q.entries) == [k for k in src if k not in expected]
                assert q.pages.free == [src[k].page for k in expected]
                assert q.pages.refs == [int(k not in expected) for k in src]
                assert q.evictions == 0
    elif harness.API == "submit_group":
        for rows in env["scenarios"]:
            ref = harness.ContinuousBatcher(env["e"], chunked_prefill=True)
            for row in rows:
                ref.submit(*row)
            for op in ops.values():
                q = harness.ContinuousBatcher(env["e"], chunked_prefill=True)
                assert op(q, rows) is None
                assert q.pending == ref.pending and not q.running and not q._submitting
    elif harness.API == "load_pages":
        with harness.torch.inference_mode():
            for texts, template in env["cases"]:
                ref = env["new"](len(texts), template.data[0].nbytes)
                harness.baseline(texts, ref)
                for op in ops.values():
                    pool = env["new"](len(texts), template.data[0].nbytes)
                    assert op([s.encode().decode() for s in texts], pool) is None
                    assert pool.refs == ref.refs and pool.free == ref.free
                    assert harness.torch.equal(pool.data.view(harness.torch.uint8),
                                               ref.data.view(harness.torch.uint8))
    else:
        raise ValueError(harness.API)


def collect(measure, ops, reference):
    raw = []
    gc.collect()
    gc.disable()
    try:
        for p in range(1 - WARM, PAIRS + 1):
            order = ["on", "off"] if p % 2 else ["off", "on"]
            # Keep the pair adjacent and balance the reference before/after both orders.
            if reference:
                order.insert(0 if (p-1) % 4 < 2 else 2, next(iter(reference)))
            row = dict(pair=p, phase="warm" if p <= 0 else "formal", order=order)
            for k in order:
                if k in ops:
                    row[k] = [measure(ops[k], p) for _ in range(REPEATS)]
                else:
                    row[k] = [reference[k](p) for _ in range(REPEATS)]
            raw.append(row)
    finally:
        gc.enable()
    return raw


def summarize(raw, names, seed):
    import numpy as np

    # Columns: weighted trial, then the four bins. Keep a whole pair together
    # across all arms and all columns in every bootstrap draw.
    data = np.array([[[[x, *bins] for x, bins in row[k]] for k in names]
                     for row in raw if row["phase"] == "formal"])
    assert data.shape == (PAIRS, len(names), REPEATS, 5)
    assert np.isfinite(data).all() and (data > 0).all()
    np.testing.assert_allclose(data[..., 0], data[..., 1:] @ WEIGHTS, rtol=1e-12)
    positions = np.median(data, axis=2)
    central = np.median(positions, axis=0)
    idx = np.random.default_rng(seed).integers(0, PAIRS, size=(DRAWS, PAIRS))
    draws = np.median(positions[idx], axis=1)
    stats = dict(medians={k: float(x[0]) for k, x in zip(names, central)},
                 bins={k: x[1:].tolist() for k, x in zip(names, central)},
                 comparisons={}, seed=seed)

    def compare(a, b):
        i, j = names.index(a), names.index(b)
        diff = central[j] - central[i]
        boot = draws[:, j] - draws[:, i]
        ci = np.percentile(boot, [2.5, 97.5], axis=0)
        pct_ci = np.percentile(100 * boot / draws[:, j], [2.5, 97.5], axis=0)

        def result(k):
            return dict(saved_us=float(diff[k]), ci95_us=ci[:, k].tolist(),
                        saved_pct=float(100 * diff[k] / central[j, k]),
                        ci95_pct=pct_ci[:, k].tolist())

        stats["comparisons"][f"{a}_vs_{b}"] = dict(
            weighted=result(0), bins=[result(k) for k in range(1, 5)])

    compare("on", "off")
    if "anchor" in names:
        compare("on", "anchor")
    if "baseline" in names:
        compare("on", "baseline")
        compare("off", "baseline")
    off = stats["medians"]["off"]
    stats["threshold_us"] = dict(weighted=0.05 * off, last_bin_only=0.125 * off)
    lo, hi = stats["comparisons"]["on_vs_off"]["weighted"]["ci95_pct"]
    stats["effect"] = ("faster" if lo > 5 else "slower" if hi < -5
                       else "within_margin" if lo > -5 and hi < 5 else "uncertain")
    return stats


def main():
    if not __debug__:
        raise RuntimeError("assertions required")
    if not (BRANCH / "hybridinfer/__init__.py").is_file():
        raise FileNotFoundError(BRANCH / "hybridinfer")
    sys.path.insert(0, str(BRANCH))
    import torch
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    from hybridinfer.core import cache, scheduler, snapshot
    import test_prune, test_fanout, test_load

    jobs = [
        ("r001", "A", test_prune, cache.PrefixStore.invalidate),
        ("r002", "B", test_fanout, scheduler.ContinuousBatcher.submit_group),
        ("r003", "B", test_load, snapshot.load_pages),
    ]
    files = [Path(__file__), ROOT / "checks/review123.md",
             *(ROOT / f"{h.__name__}.py" for _, _, h, _ in jobs),
             *sorted((BRANCH / "hybridinfer").rglob("*.py"))]
    meta = dict(scope="supplemental integrated CPU ablation only", python=sys.version,
                torch=torch.__version__, weights=WEIGHTS, pairs=PAIRS, warm_pairs=WARM,
                repeats=REPEATS, bootstrap_draws=DRAWS, threads=torch.get_num_threads(),
                unit="us/call", raw_layout="[weighted, [bin1, bin2, bin3, bin4]] per repeat",
                estimator="median of position medians, weighting each repeat before medians",
                interval="95% percentile bootstrap resampling paired positions",
                saving="a_vs_b: b - a, percent relative to b. Anchor is a partial probe only.",
                sha256={p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in files})
    report = {"meta": meta}
    ready = []
    for key, side, harness, fn in jobs:
        ops, edited = arms(fn)
        _, measure = harness.make()
        verify_inputs(harness, measure, ops)
        reference = {}
        if harness is test_fanout:
            reference["anchor"] = lambda p, probe=anchor(): probe()
        elif harness is test_load:
            reference["baseline"] = lambda p, run=measure: run(test_load.baseline, p)
        ready.append((key, measure, ops, reference))
        report[key] = dict(api=harness.API, side=side, off_source=edited, verified_bins=4)
    for i, (key, measure, ops, reference) in enumerate(ready):
        raw = collect(measure, ops, reference)
        stats = summarize(raw, [*ops, *reference], SEED + i)
        report[key].update(stats, raw=raw)
        print(key, stats["medians"], stats["comparisons"]["on_vs_off"]["weighted"],
              stats["effect"], flush=True)
    out = ROOT / "report/ablation.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
                   encoding="utf8")


if __name__ == "__main__":
    main()
