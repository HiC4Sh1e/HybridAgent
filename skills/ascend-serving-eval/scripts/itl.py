"""Paired decode evidence. Round and delivery clocks are separate, integer nanoseconds."""
from statistics import mean
import math

OBJECTIVES = ("itl_ms", "model_ms", "target_ms")


def need(condition, detail):
    if not condition:
        raise ValueError("ITL: " + detail)


def distribution(values):
    ordered = sorted(values)
    stats = {f"p{q}": ordered[(len(ordered)*q+99)//100-1] for q in (50, 90, 99)}
    return dict(n=len(ordered), mean=mean(ordered), **stats, maximum=ordered[-1])


def events(rows, width):
    need(type(rows) is list and rows, "缺少真实轮或包")
    for row in rows:
        need(type(row) is list and len(row) == width and
             all(type(v) is int and 0 <= v < 2**63 for v in row), "事件格式或整数范围错误")
    return rows


def sample(run, tokens):
    need(type(run) is dict and run.get("first_count") == 1 and type(run["first_count"]) is int,
         "首包多枚或未知，须另查真实首枚边界")
    need(run.get("round_source") == "active_model" and run.get("quality_ok") is True,
         "缺少真实活跃轮或质量验收")
    need(isinstance(run.get("plan"), str) and run["plan"].strip(), "缺少执行计划")
    rounds = events(run.get("rounds"), 8)
    packets = events(run.get("packets"), 2)
    for wall, model, target, proposed, accepted, extra, cut, emitted in rounds:
        need(0 < target <= model <= wall, "模型暴露时间与轮边界不符")
        need(accepted <= proposed and extra <= 1 and emitted == accepted + extra - cut,
             "候选或实际净交付不守恒")
    for _, count in packets:
        need(count > 0, "空交付包")
    span = sum(x[0] for x in rounds)
    need(sum(t for t, _ in packets) == span, "轮总时长与交付跨度不符")
    need(sum(x[-1] for x in rounds) == sum(n for _, n in packets) == tokens - 1,
         "实际交付与输出目标不符")
    proposed = sum(x[3] for x in rounds)
    accepted = sum(x[4] for x in rounds)
    row = dict(tpot_ms=span/1e6/(tokens-1), tokens_per_round=(tokens-1)/len(rounds),
               acceptance=accepted/proposed if proposed else None,
               proposed=proposed, accepted=accepted)
    for i, key in enumerate(OBJECTIVES):
        row[key] = distribution([r[i]/1e6 for r in rounds])
    row["round_count"] = len(rounds)
    row["yield_distribution"] = distribution([r[-1] for r in rounds])
    row["round_acceptance"] = (distribution([r[4]/r[3] for r in rounds if r[3]])
                               if proposed else None)
    row["packet_ms"] = distribution([gap/1e6 for gap, _ in packets])
    return row


def analyze(data, target=None):
    need(type(data) is dict, "缺少配对证据")
    tokens, limit, pairs = (data.get(k) for k in ("output_tokens", "limit", "pairs"))
    need(type(tokens) is int and tokens >= 1024 and (target is None or target == tokens),
         "定长基准要求匹配目标且至少 1024 枚")
    need(type(limit) in (int, float) and 0 <= limit < 1 and math.isfinite(limit),
         "须明确预登记相对退化容差")
    need(type(pairs) is list and pairs, "缺少样本")
    cases, flags, seen = [], [], set()
    for pair in pairs:
        need(type(pair) is dict, "样本必须为对象")
        kind, ident = pair.get("kind"), pair.get("id")
        need(kind in ("service", "fixed", "low") and type(ident) is str and ident.strip()
             and (kind, ident) not in seen, "样本标识重复或无效")
        seen.add((kind, ident))
        a, b = pair.get("base"), pair.get("candidate")
        before, after = sample(a, tokens), sample(b, tokens)
        if kind == "fixed":
            need(a["plan"] == b["plan"] and
                 [r[3:] for r in a["rounds"]] == [r[3:] for r in b["rounds"]],
                 "固定对照的计划或逐轮工作量不一致")
        u, v = before["tokens_per_round"], after["tokens_per_round"]
        old, new = before["itl_ms"]["mean"], after["itl_ms"]["mean"]
        # Change ITL first at fixed baseline yield, then change yield.
        change = dict(round_effect_ms=(new-old)/u, yield_effect_ms=new*(1/v-1/u),
                      tpot_ms=after["tpot_ms"] - before["tpot_ms"])
        regressions = []
        for key in OBJECTIVES:
            for stat in ("mean", "p99"):
                ratio = after[key][stat]/before[key][stat] - 1
                change[key + "_" + stat] = ratio
                if ratio > limit + 1e-12:
                    regressions.append(key + "_" + stat)
        if regressions:
            flags.append(dict(kind=kind, id=ident, metrics=regressions,
                              masked_by_tpot=change["tpot_ms"] < 0))
        cases.append(dict(kind=kind, id=ident, base=before, candidate=after, change=change))
    summary = {}
    for kind in ("service", "fixed", "low"):
        group = [p for p in cases if p["kind"] == kind]
        if not group:
            continue
        summary[kind] = {}
        for side in ("base", "candidate"):
            rows = [p[side] for p in group]
            proposed = sum(r["proposed"] for r in rows)
            count = sum(r["round_count"] for r in rows)
            summary[kind][side] = dict(
                weighted_ms={k: sum(r[k]["mean"]*r["round_count"] for r in rows)/count
                             for k in OBJECTIVES},
                tokens_per_round=len(rows)*(tokens-1)/count,
                tpot_ms=distribution([r["tpot_ms"] for r in rows]),
                acceptance=sum(r["accepted"] for r in rows)/proposed if proposed else None,
                **{k: distribution([r[k]["mean"] for r in rows]) for k in OBJECTIVES})
    need("service" in summary and "fixed" in summary, "需同时提交实际策略与固定计划对照")
    for side in ("base", "candidate"):
        rate = summary["service"][side]["acceptance"]
        if rate is not None and summary["fixed"][side]["acceptance"] is not None:
            need("low" in summary, "投机路径需补低接受率或贪心对照")
            low = summary["low"][side]["acceptance"]
            need(low is None or low < rate, "低接受率对照没有降低接受率")
    return dict(requests=cases, by_load=summary, review=flags, limit=limit)
