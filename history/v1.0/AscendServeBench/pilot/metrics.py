"""离线复算短序列合成样例。只读取 pilot/input/metrics.json，不采集硬件数据。"""
import json
from collections import Counter
from math import isfinite
from pathlib import Path
from statistics import fmean


INPUT = Path(__file__).with_name("input") / "metrics.json"
STATUSES = ("completed", "rejected", "failed", "cancelled", "timeout", "in_flight")


def number(x, *, integer=False, positive=False):
    if (type(x) not in (int, float) or (integer and type(x) is not int)
            or not isfinite(x) or x < 0 or (positive and x == 0)):
        raise ValueError(f"非法数值 {x!r}")
    return x


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def distribution(values):
    """Nearest rank，升序第 ceil(n*p/100) 项，序号从 1 开始。"""
    xs = sorted(values)
    n = len(xs)
    return {
        "n": n, "mean": fmean(xs) if n else None,
        **{f"p{p}": xs[(n * p + 99) // 100 - 1] if n else None for p in (50, 90, 99)},
        "max": xs[-1] if n else None,
    }


def breakdown(span, delivered, rounds):
    """这里的 delivered 只计首 token 之后。先求和再除，同样适用于多请求汇总。"""
    if rounds is None:
        return None  # 缺轮次记录，不能用包数填补。
    proposed = accepted = trimmed = actual = model = 0
    for draft, keep, cut, other, duration in rounds:
        for count in (draft, keep, cut, other):
            number(count, integer=True)
        if not cut <= keep <= draft:
            raise ValueError("必须满足裁尾数 <= 接受数 <= 提出数")
        proposed += draft
        accepted += keep
        trimmed += cut
        actual += keep - cut + other
        if duration is not None:
            model += number(duration)
    if actual != delivered or model > span or (not delivered and rounds):
        raise ValueError("轮次记录与首末交付跨度或交付量不符")
    r = len(rounds)
    result = {
        "active_rounds": r, "delivered_after_first": actual,
        "proposed": proposed, "accepted": accepted, "trimmed_accepted": trimmed,
        "acceptance": ratio(accepted, proposed),
        "itl_ms": ratio(span, r), "tokens_per_round": ratio(actual, r),
    }
    if any(r[-1] is None for r in rounds):
        return dict(result, model_ms=None, residual_ms=None)
    return {
        **result, "model_ms": model, "residual_ms": span - model,
        "model_ms_per_round": ratio(model, r), "residual_ms_per_round": ratio(span - model, r),
        "model_ms_per_token": ratio(model, actual), "residual_ms_per_token": ratio(span - model, actual),
    }


def decode(row):
    packets = row["packets"]
    if not packets or packets[0][1] != 1:
        raise ValueError("本例要求首包只含一枚实际交付的 token")
    times = [number(t) for t, _ in packets]
    tokens = sum(number(k, integer=True, positive=True) for _, k in packets)
    gaps = [number(b - a) for a, b in zip(times, times[1:])]
    span = times[-1] - times[0]
    return {
        "ttft_ms": times[0], "last_ms": times[-1], "span_ms": span, "output_tokens": tokens,
        "tpot_ms": ratio(span, tokens - 1), "packet_gaps_ms": gaps,
        "max_packet_gap_ms": max(gaps, default=None),
        "decode": breakdown(span, tokens - 1, row.get("rounds")),
    }


def utilization(data):
    """只演示同一窗口和卡组、同精度的稠密有效模型 FLOP 口径。"""
    m = data.get("mfu") or {}
    if (m.get("definition") != "useful_target_prefill_and_decode_dense_fma2"
            or m.get("precision") != "BF16" or m.get("precision") != m.get("peak_precision")
            or m.get("window_ms") != data["window_ms"]
            or m.get("allocated_cards") != data["allocated_cards"]
            or m.get("useful_prefill_flops") is None or m.get("useful_decode_flops") is None
            or not m.get("dense_peak_flops_per_card_s")):
        return {"fraction": None, "note": "缺少匹配的有效工作量、峰值、精度、卡数或窗口，不估算。"}
    capacity = (number(m["dense_peak_flops_per_card_s"], positive=True)
                * data["allocated_cards"] * data["window_ms"] / 1000)
    work = number(m["useful_prefill_flops"]) + number(m["useful_decode_flops"])
    if work > capacity:
        raise ValueError("有效工作量超过假定峰值容量，需复核 MFU 口径")
    return {"fraction": work / capacity, "useful_flops": work, "capacity_flops": capacity,
            "excluded_extra_flops": m.get("extra_flops"),
            "note": "假设的有效目标模型 FLOP 与同精度峰值容量之比，不能说明硬件忙碌率或可优化空间。"}


def compare(rows, probe):
    base = rows[probe["baseline_id"]]
    a, b = decode(base), decode(probe)
    if (not base["correct"] or a["output_tokens"] != b["output_tokens"]
            or any(not base.get(k) or base[k] != probe.get(k) for k in ("input_id", "output_id"))):
        raise ValueError("对照要求相同输入和逐 token 相同的正确输出")
    if any(x["decode"] is None or x["decode"]["acceptance"] is None for x in (a, b)):
        raise ValueError("对照需要真实轮次与提出记录")
    # 两种替换顺序均从 A 到 B。顺序间贡献的差异来自两项的交互。
    itl_first = b["decode"]["itl_ms"] / a["decode"]["tokens_per_round"]
    yield_first = a["decode"]["itl_ms"] / b["decode"]["tokens_per_round"]
    return {
        "baseline_id": base["id"], "probe": b,
        "itl_then_yield_delta_ms": [itl_first - a["tpot_ms"], b["tpot_ms"] - itl_first],
        "yield_then_itl_delta_ms": [yield_first - a["tpot_ms"], b["tpot_ms"] - yield_first],
        "interaction_ms": b["tpot_ms"] - itl_first - yield_first + a["tpot_ms"],
        "higher_acceptance_but_slower": (
            b["decode"]["acceptance"] > a["decode"]["acceptance"] and b["tpot_ms"] > a["tpot_ms"]
        ),
    }


def evaluate(data):
    if data.get("synthetic") is not True:
        raise ValueError("仅用于合成样例")
    window = number(data["window_ms"], positive=True)
    cards = number(data["allocated_cards"], integer=True, positive=True)
    slo = {k: number(data["slo"][k]) for k in ("ttft_ms", "tpot_ms", "max_packet_gap_ms")}
    rows, completed = {}, {}
    counts = Counter()
    for row in data["requests"]:
        key, state = row["id"], row["status"]
        start = number(row["submit_ms"])
        if not key or key in rows or state not in STATUSES or start >= window:
            raise ValueError(f"重复或非法请求、状态或到达时刻 {key!r}")
        counts[state] += 1
        rows[key] = row
        if state != "completed":
            continue
        x = decode(row)
        if start + x["last_ms"] >= window or type(row["correct"]) is not bool:
            raise ValueError(f"完成不在窗口内或缺少质量判定 {key}")
        if x["output_tokens"] == 1 and row.get("natural_eos") is not True:
            raise ValueError("单枚完成需明确为自然结束")
        missed = [k for k, limit in slo.items() if x[k] is not None and x[k] > limit]
        if not row["correct"]:
            missed.append("incorrect")
        completed[key] = dict(x, missed=missed, qualified=not missed)

    samples = list(completed.values())
    passed = [x for x in samples if x["qualified"]]
    good_tokens = sum(x["output_tokens"] for x in passed)
    tpot = distribution(x["tpot_ms"] for x in samples if x["tpot_ms"] is not None)
    span = sum(x["span_ms"] for x in samples)
    delivered = sum(x["output_tokens"] - 1 for x in samples)
    rounds = None
    if all(x["decode"] is not None for x in samples):
        rounds = [r for key in completed for r in rows[key]["rounds"]]
    card_seconds = cards * window / 1000
    return {
        "warning": "纯合成短输出算术示例，少于 1024 token。小样本 P99 可能只是最大值，不能推断生产性能。",
        "method": "逐请求 TPOT 等权，取全部完成且 N>1 的请求，含未达标者。分位为升序第 ceil(n*p/100) 项。"
                  "首包单枚，D/(N-1) = (D/活跃轮数) / ((N-1)/活跃轮数)。余量含必要工作及等待，不能都归因于框架。",
        "slo": slo, "window_ms": window, "allocated_cards": cards, "arrivals": len(rows),
        "counts": {k: counts[k] for k in STATUSES},
        "qualified_requests": len(passed), "qualified_output_tokens": good_tokens,
        "qualified_fraction": ratio(len(passed), len(rows)),
        "qualified_requests_per_card_s": len(passed) / card_seconds,
        "qualified_output_tokens_per_card_s": good_tokens / card_seconds,
        "request_tpot_ms": tpot, "single_token_excluded": len(samples) - tpot["n"],
        "worst_tpot_request_ids": [k for k, x in completed.items() if tpot["n"] and x["tpot_ms"] == tpot["max"]],
        "mean_hides_tail": bool(tpot["n"] and tpot["mean"] <= slo["tpot_ms"] < tpot["p99"]),
        "packet_gap_ms": distribution(g for x in samples for g in x["packet_gaps_ms"]),
        "pooled": {"span_ms": span, "token_weighted_tpot_ms": ratio(span, delivered),
                   "decode": breakdown(span, delivered, rounds)},
        "mfu": utilization(data), "completed": completed,
        "comparison_outside_window": compare(rows, data["probe"]) if data.get("probe") else None,
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(json.loads(INPUT.read_text(encoding="utf-8"))),
                     indent=2, ensure_ascii=False, allow_nan=False))
