---
name: ascend-bench-rsi
description: 基于 HybridRSI 组织两位隔离专家与独立评审员，盲评昇腾推理设计、验证评测题库和 Skill 的效果，按真实测量分别改进专家方法与评审员。用于评测方法的持续优化和方案对照。
---

# 默认采用三 Agent 方案实验

分别用全新上下文派发两位专家。一位获得完整 ascend-serving-eval 和评测集，另一位不加载附加技能。两人的任务和预算相同。唯一评审员使用 ascend-design-review 盲审所有方案。发卷前读 [三方流程和数据合同](references/panel.md)。主持者只负责调度和核验，不替代专家作答。

- 在全新目录准备 [任务参数](references/objective.json)、task.md 和获准公开的输入。锁定负载、指标、精度、SLO、隔离及预算。用 scripts/panel.py 创建限次试验并发放独立票。用 scripts/panel_host.py 启动 HybridRSI 看板，立即 watch，按真实 revision 提交 panel 假设。
- 交付设计前不动工程。按 [专家交付合同](references/expert.md) 收齐两份方案，人工检查泄漏，使用 gate.py blind 随机匿名化。评审员只看分发的 review 目录，先封存裁决与预测，再用 gate.py approve 按许可交付。primary 可按授权范围实施，control 仅作隔离对照，none 禁止实施。没有实测权限时明确保留缺口。
- 先核实批准范围和实现一致性，再用 measure.py begin 创建回执。调用受信运行器留存证据，raw_pairs.py 重建配对，measure.py seal 封存，跟踪看板至退出并核验，panel.py status 汇总。不能把优选率当成实测胜率，不能给未实测的对照补分。
- 目标是引导专家找到可实施且可信的方案。按 [接近与能力边界](references/guidance.md) 区分实测胜出、实质接近、共同盲区和测量未定。允许双方同样优秀，或双方在当前条件下都接近但尚未最优。不要为提高高级专家胜率而人为拉开差距。每轮标出专家材料与评审员各自的改进假设，独立验证。每次只改一方，保留原版并使用未见题。评审员优化依据实测误差与长期风险，禁止按专家身份调分。默认最多 5 轮，连续 3 轮未达标就停下复盘，同版连续 3 题达到实测更优或等价便转人工复核。达到确认条件也要人工决定。不得自动覆盖正式技能、申请设备、推送或合并引擎。

只评测服务功能时用 ascend-serving-eval。需要分解题面与方法贡献、复核旧版故障召回时再读 [历史五组实验](references/legacy.md)。该协议与三方优选试验分别统计。
