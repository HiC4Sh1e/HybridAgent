"""Recompute the two historical comparisons. No runtime, device or network required."""

import csv
import hashlib
import io
import json
import sys
from math import isclose, isfinite
from pathlib import Path


def check(ok, message):
    if not ok:
        raise ValueError(message)


def indexed(raw):
    rows = {}
    phases = ("front", "score", "select_q", "exchange", "gather_mix", "o_reduce")
    layers = (2, 8, 14, 20, 24, 28, 32, 36)
    lengths = (6144, 16384, 65536)
    modes = ("tp8", "rows", "reindex")
    for r in csv.DictReader(io.StringIO(raw)):
        key = int(r["length"]), r["mode"], int(r["layer"])
        check(key not in rows, f"duplicate {key}")
        row = {k: float(r[k]) for k in (*phases, "total", "ticks_us")}
        check(all(isfinite(v) and v >= 0 for v in row.values()), f"invalid {key}")
        check(isclose(sum(row[k] for k in phases), row["total"], abs_tol=4e-6),
              f"phase sum {key}")
        rows[key] = row
    check(set(rows) == {(n, m, i) for n in lengths for m in modes for i in layers},
          "incomplete or unexpected grid")
    print("\nP03  sums in CSV units. Positive net means less time than tp8.")
    print("length mode    layers     score+select_saved exch_added other_added tp8_sum mode_sum net_saved net_pct")
    for n in lengths:
        for m in modes[1:]:
            for group, ids in (("2,8,14", layers[:3]), ("20", (20,)),
                               ("24-36", layers[4:]), ("all", layers)):
                def subtotal(mode, *fields):
                    return sum(rows[n, mode, i][k] for i in ids for k in fields)

                def saved(*fields):
                    return subtotal("tp8", *fields) - subtotal(m, *fields)

                base = subtotal("tp8", "total")
                compute = saved("score", "select_q")
                exchange = -saved("exchange")
                other = -saved("front", "gather_mix", "o_reduce")
                net = saved("total")
                print(f"{n:6} {m:7} {group:7} {compute:18.4f} {exchange:10.4f}"
                      f" {other:11.4f} {base:8.3f} {base-net:8.3f} {net:9.4f} {100*net/base:7.3f}")
    print("length mode    layer   score+select_saved exchange_added net_saved")
    for n in lengths:
        for m in modes[1:]:
            for i in layers:
                b, c = rows[n, "tp8", i], rows[n, m, i]
                sc = b["score"] + b["select_q"] - c["score"] - c["select_q"]
                print(f'{n:6} {m:7} {i:5} {sc:20.4f} {c["exchange"] - b["exchange"]:14.6f}'
                      f' {b["total"] - c["total"]:9.4f}')


TARGET = "ag_fused_target_40l_mx4direct_kernel"
TAIL = "ag_fused_draft_tail_input_mte_k"
SEED = "ag_fused_verifier_seed_mte_k"
JE = "ag_comm_journal_and_sharded_embed_bf16_k"
DRAFT = "ag_fused_draft_chain_mx4direct_kernel"
MERGED = "ag_fused_je_draft_chain_mx4direct_kernel"


def device(raw, mode):
    rows = {}
    kernels = [TARGET, TAIL, SEED] + ([MERGED] if mode == "four" else [JE, DRAFT])
    expected = {k: 171 for k in kernels} | {"Fill": 1, "ZerosLike": 1}
    for r in json.loads(raw):
        n = r["length"]
        check(r["mode"] == mode and n not in rows, "bad or duplicate device row")
        counts = r["op_counts_by_rank"]
        check(r["rounds"] == 171 and len(counts) == 8 and all(c == expected for c in counts),
              f"unexpected rank counts in {mode} at {n}")
        check(abs(sum(expected.values()) / r["rounds"] - r["tasks_per_round"]) < .00051,
              "tasks per round")
        for total, parts in [("busy_us", r["op_us"]), ("uncovered_us", r["gap_before_us"]),
                             ("span_us", {k: r[k] for k in ("busy_us", "uncovered_us")})]:
            check(abs(sum(parts.values()) - r[total]) <= .001 * (1 + len(parts)) / 2,
                  f"{mode} {n} {total} sum")
        rows[n] = r
    check(set(rows) == {6144, 262144}, "unexpected device lengths")
    return rows


def compare(five, four):
    print("\nG02  five minus four in us per round. Each variant has 8 ranks x 171 rounds.")
    for n in sorted(five):
        a, b = five[n], four[n]
        print(f'length={n} tasks/rank/round={a["tasks_per_round"]}->{b["tasks_per_round"]}')
        span = a["span_us"] - b["span_us"]
        for field in ("span_us", "max_span_us", "busy_us", "uncovered_us"):
            delta = a[field] - b[field]
            print(f"  {field:16} {a[field]:8.3f} -> {b[field]:8.3f}  saved={delta:8.3f}"
                  f" ({100 * delta / a[field]:.3f}% of five's {field})")
        x, y = a["op_us"], b["op_us"]
        pieces = {"target": x[TARGET] - y[TARGET],
                  "je+draft": x[JE] + x[DRAFT] - y[MERGED],
                  "tail": x[TAIL] - y[TAIL], "seed": x[SEED] - y[SEED],
                  "fill+zeros": x["Fill"] + x["ZerosLike"] - y["Fill"] - y["ZerosLike"],
                  "uncovered": a["uncovered_us"] - b["uncovered_us"]}
        for field, delta in pieces.items():
            print(f"  {field:16} saved={delta:8.3f} ({100 * delta / span:7.3f}% of span delta)")
        print(f"  rounding residual={span - sum(pieces.values()):.3f}")
        print('  four gaps before MERGED, TAIL, TARGET, SEED:',
              *(b["gap_before_us"][k] for k in (MERGED, TAIL, TARGET, SEED)))


def main(folder):
    def read(name):
        data = (folder / name).read_bytes()
        print(name, hashlib.sha256(data).hexdigest())
        return data.decode("utf-8-sig")

    index = read("ds41-indexed.csv")
    four = device(read("ds41-stock-1k-four-device.json"), "four")
    five = device(read("ds41-stock-1k-five-device.json"), "five")
    indexed(index)
    compare(five, four)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python replay.py <benchmark-directory>")
    main(Path(sys.argv[1]))
