# 模块输入输出与源码索引

[返回流程图](README.md) · [下载交互版](https://github.com/HiC4Sh1e/HybridAgent/raw/refs/heads/main/docs/rsi-flow/out/RSI.html)

以下说明和流程图来自同一份数据。编号 1.1 至 1.7 表示处理过程，D1 至 D4 表示留存数据。

## 1.1   HybridRSI · 制定实验计划

从最小引擎或既有 HybridInfer 开始。主持者定义问题，HybridRSI 创建工作区并读历史，BenchRSI 另行冻结评测任务。

- **输入来自**　任务方与数据集（任务约束）、知识上游  ·  只读参考（知识引用）、核验精度与收益（引擎反馈）
- **输出送往**　双专家独立设计（共同任务）、构建候选执行器（常规优化计划  ·  基线与候选）

| 模块或环节 | 处理与交付 |
|---|---|
| init · 构建 | 输入工作目录，或用 --engine 指定可信源码。生成 service.json、policy.py、optimization.json。导入引擎时记录 source.json，权重和编译产物另外准备。 |
| smoke / serve · 可运行性 | 验证输出、命中、健康状态和代际切换。apply / undo 在同进程替换策略，restart / rollback 经新旧进程移交状态或回退。 |
| cycle · 外环复盘 | 读相同场景和条件下的成功、失败与来源，形成待验证假设。--waiting 可只读复盘，加 --engine 且计划支持离线筛选时会做 CPU 检查。 |
| 两条出口 | 普通引擎计划直接使用可信基线与候选。评测引导效果时，由 HybridAgent 将冻结任务发给两位专家，先取得实施许可。 |

本地模型已验证快照与回退接口。八卡完整模型的状态不能直接套用本地快照。

[工作区生成](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/hybridrsi/scaffold.py) · [热重启与回退](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/hybridrsi/runtime.py) · [外环复盘](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/hybridrsi/campaign.py) · [可选计划](https://github.com/HiC4Sh1e/HybridRSI/tree/fb3ded4af4c242996aa2f358f7235b7725636534/examples)

## 1.2   HybridAgent · 双专家独立设计

两位设计者用相同底模、预算、工具和公开任务，唯一干预是高级专家获得评测技能和题库。

- **输入来自**　制定实验计划（共同任务）、专家与评审版本（专家技能）
- **输出送往**　匿名评审与授权（匿名方案 A/B）

| 模块或环节 | 处理与交付 |
|---|---|
| 共同输入 | task.md、objective.json 与允许公开的文件。隐藏验收数据和其他专家的方案不能进入专家目录。 |
| 基础专家 P | 独立分析功能、性能、风险与可落地方案，不附加技能。 |
| 高级专家 | 用条件追问检查负载、成本、失效条件与回退。对确实不适用的能力可以说明理由并略过。 |
| 输出 | 每人独立交一份 proposal.json，陈述机制、成本、风险、验证与回退。主持者核查泄露风险后，用 gate.py blind 随机映射为 A/B。 |

三 Agent 指两位设计者和一位评审员。正式隔离由主持环境提供，仅分目录不等于进程或系统账户隔离。

[专家交付合同](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/skills/ascend-bench-rsi/references/expert.md) · [专家方法](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/skills/ascend-serving-eval/SKILL.md) · [隔离发卷](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/skills/ascend-bench-rsi/scripts/dispatch.py)

## 1.3   HybridAgent · 匿名评审与授权

评审员只看公共材料、匿名方案和评审技能，在接触任何隐藏实测前封存判断。

- **输入来自**　双专家独立设计（匿名方案 A/B）、专家与评审版本（评审员技能）
- **输出送往**　封存裁决与预测（裁决书）

| 模块或环节 | 处理与交付 |
|---|---|
| 输入 | 匿名 A/B、目标和评审合同。身份、历史分数和本轮验收结果均不可见。 |
| 第一性原理 | 推算必要运算、字节、同步与关键路径，复核实际触发的回退成本，检查两案共同盲区。 |
| 裁决输出 | verdict.json 记录优选、并列、暂缓或双拒、概率与预测范围，另逐案声明允许实施的范围。 |
| 交接 | 主持者执行 gate.py approve 并归档授权。落选但获准对照的方案只可隔离验证。 |

评审偏好和实测结果分别记录。缺乏对照实测时不得填补胜负或认定漏选。

[评审技能](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/skills/ascend-design-review/SKILL.md) · [盲化与授权](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/skills/ascend-bench-rsi/scripts/gate.py) · [三方协议](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/skills/ascend-bench-rsi/references/panel.md)

## 1.4   HybridInfer · 构建候选执行器

候选由实施者在获准范围内开发，或来自可信计划中已登记的实现。HybridInfer 提供工厂、模型适配和执行接口。

- **输入来自**　封存裁决与预测（按案放行）、制定实验计划（常规优化计划  ·  基线与候选）、后端仓库  ·  执行依赖（固定源码）
- **输出送往**　执行配对实验（执行器与配置）

| 模块或环节 | 处理与交付 |
|---|---|
| 工厂与请求 | hybridinfer.create(config) 以 model、backend、hardware 和 mode 选定 worker。infer 接收 token_ids、max_new_tokens 等模式专属参数，health 检查健康状态，close 释放实例。 |
| CPU 实际执行 | backends/cpu 与 core 下的调度、缓存和快照运行小型参考模型。单独的 simulate.py 读取工作量与校准表，只预测时延。 |
| 昇腾完整模型 | DeepSeek-V4.1-Flash-1017 按模式使用 TPOT41 单请求或多批，或 vLLM-Ascend 单请求直调与整引擎对照。实际入口也可通过专用基准脚本调用。 |
| 输出 | 基线与候选的代码版本、构建摘要、可运行 worker 或命令。实际执行后返回 token、命中与可用统计，逐槽观测可由回调补采。 |

BenchRSI 的调度、恢复与路由优化保留在本地 bench/panel3-cpu-serving 分支 af65318。主线 7cafb6e 与该分支分别演进。

[统一工厂](https://github.com/HiC4Sh1e/HybridInfer/blob/7cafb6ed03dd2c3977fc990627ec180d08f0ece5/hybridinfer/core/factory.py) · [源码分工](https://github.com/HiC4Sh1e/HybridInfer/blob/7cafb6ed03dd2c3977fc990627ec180d08f0ece5/docs/STRUCTURE.md) · [CPU 路径](https://github.com/HiC4Sh1e/HybridInfer/blob/7cafb6ed03dd2c3977fc990627ec180d08f0ece5/docs/CPU.md) · [模型与后端](https://github.com/HiC4Sh1e/HybridInfer/blob/7cafb6ed03dd2c3977fc990627ec180d08f0ece5/docs/BACKENDS.md) · [实验分支快照](https://github.com/HiC4Sh1e/HybridAgent/tree/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/history/HybridInfer-Panel5/versions/r005/hybridinfer/core)

## 1.5   HybridRSI · 执行配对实验

按任务选择 CPU、常驻筛选或独立设备验收。BenchRSI 由受信运行器执行，HybridRSI 提供看板与可复用的实验能力。

- **输入来自**　构建候选执行器（执行器与配置）、计算资源与运行材料（执行环境）
- **输出送往**　核验精度与收益（输出与时序）

| 模块或环节 | 处理与交付 |
|---|---|
| CPU / 离线筛选 | cycle PLAN --waiting --engine ENGINE 先校验输出、命中和恢复，再仿真 TP8。offline.screen 冻结预测，ranking 与 queue 给出优先次序。 |
| 常驻搜索 · 可选 | 根目录 campaign.py 调用 inner41.py 采集热点与候选计时，由 outer.py 或 Coding Agent 从可执行组合中选取下一轮。watch / profile / try / next 通过 shared_board.json 交互。输出设备事件、逐卡 profile 与切图日志。 |
| 独立验收 | 静态计划用 optimize PLAN。带离线筛选的设备计划复核 screen、引擎摘要与可执行命令，用独立进程交替 AB / BA，按计划加 A/A 噪声对照。 |
| BenchRSI 分支 | 只执行获准实现。measure.py begin 生成回执，受信运行器保留原始证据，raw_pairs.py 重建配对，measure.py seal 封存结果。 |

常驻筛选、仿真和独立验收的证据等级不同。候选提速须由目标环境的正式可比测量支持。

[Agent 主持流程](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/MODE_A.md) · [常驻筛选](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/campaign.py) · [仿真筛选](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/hybridrsi/offline.py) · [独立实测](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/hybridrsi/experiment.py) · [评测回执](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/skills/ascend-bench-rsi/scripts/measure.py)

## 1.6   HybridRSI · 核验精度与收益

先判正确性与可比性，再看主指标、置信区间和最差场景。引擎推荐与评审员判断分开统计。

- **输入来自**　执行配对实验（输出与时序）
- **输出送往**　逐轮评测档案（归档）、基线建议与性能报告（逐场景决策）、制定实验计划（引擎反馈）

| 模块或环节 | 处理与交付 |
|---|---|
| 共同检查 | 核对输入、输出 token 或摘要、实际命中、精度、工作量、计时范围和适用的投机接受轨迹。预热与正式分开，缺少有效对照时保留缺口。 |
| 时延拆分 | TTFT 看首 token。ITL 取首枚后的时长除以实际解码轮数。TPOT 取同一时长除以后续 token 数。结合每轮净产出、接受率、逐 token P50/P90/P99 与吞吐解释变化。 |
| 引擎计划 | 检查配对收益 95% 区间、计划门槛、可用的 A/A 噪声界限、P95 和 SLO。各必要场景通过后按最差场景收益择优，否则保留基线。 |
| 评测计划 | HybridAgent 依据封存合同判定胜出、等价或未定。将裁决、预测和真实结果交给评测归档。 |
| 校准回流 | 有效的独立 NPU 样本用真实接受轨迹重算，留出检查改善才更新适用上下文的 calibration.json。历史 --archive 复算不写回。 |

解码性能应分开核查 ITL、模型单轮和 TPOT。评测协议与设备计划各有自己的主指标和门槛。

[验收条件](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/hybridrsi/experiment.py) · [实测校准](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/hybridrsi/feedback.py) · [引导效果](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/skills/ascend-bench-rsi/scripts/guidance.py) · [ITL 定义](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/skills/ascend-serving-eval/references/itl.md)

## 1.7   HybridAgent · 修订题库与技能

评测对象包括专家的引导方式和评审员的判断能力。对照实测查找偏差，原则上每次修改一项，再交给未见任务。

- **输入来自**　逐轮评测档案（评测反馈）
- **输出送往**　专家与评审版本（候选版本）

| 模块或环节 | 处理与交付 |
|---|---|
| 题库和专家技能 | 从漏选、失败重试缺失、错误提示和共同盲区提炼新问题，修订选题与条件追问。固定评审员，用独立新题检验。 |
| 评审员技能 | 根据预测误差、区间覆盖、可判样本的 Brier 分数与误选损失，修订成本推导、校准与回退判据。保持专家条件不变。 |
| 继续或停止 | 默认最多 5 轮。连续 3 题未达标就停下复盘，同版本同条件连续 3 个独立新题达标转人工复核。具体阶段可预先登记不同上限。 |
| 交付 | 留存旧版、候选规则、适用条件、反例和复验记录。专家实测更优或实质接近均可接受，不以偏袒高级专家训练裁判。 |

新技能须经新题交叉验证和人工确认。引擎分支、设备和正式发布各自独立授权。

[达标条件](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/skills/ascend-bench-rsi/references/guidance.md) · [停止规则](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/skills/ascend-bench-rsi/scripts/panel.py) · [M4 与 J5 候选](https://github.com/HiC4Sh1e/HybridAgent/tree/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/history/HybridInfer-Panel5/next)

## D1   HybridAgent · 专家与评审版本

HybridAgent 保存三份用途不同的技能、评测问题、历史试验及导出工具。

- **输入来自**　修订题库与技能（候选版本）
- **输出送往**　双专家独立设计（专家技能）、匿名评审与授权（评审员技能）

| 模块或环节 | 处理与交付 |
|---|---|
| 主持 · ascend-bench-rsi | 分配任务、控制轮次、记录证据，主持者不替专家设计或投票。 |
| 专家 · ascend-serving-eval | 按服务场景选择问题并引出能推翻自身方案的实验。当前默认 ITL 版共 74 题，基础专家不加载额外技能。 |
| 评审 · ascend-design-review | 仅交给独立评审员。按正确性、硬件代价、风险和实测可证伪性审查。 |
| 版本输出 | tools/export_skills.py 导出指定方法、追问和评审版本。专家票和评审票分开交付。 |

默认采用 ITL 专家与 J0-ITL。第五阶段实验使用冻结 70 题、M2/M3 和 J3/J4。M4 与 J5 是可选候选，尚未替代默认。

[导出工具](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/tools/export_skills.py) · [74 道题](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/docs/questions.md) · [主持技能](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/skills/ascend-bench-rsi/SKILL.md) · [版本沿革](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/EVOLUTION.md)

## D2   HybridAgent · 封存裁决与预测

主持者把审批结果转成交给实施者的材料。授权只在本轮合同内有效。

- **输入来自**　匿名评审与授权（裁决书）
- **输出送往**　构建候选执行器（按案放行）

| 模块或环节 | 处理与交付 |
|---|---|
| primary | 按批准范围实现并验证主方案。 |
| control | 只为比较与校准执行隔离对照。 |
| none | 不实施该方案，保留未验证原因。 |
| 控制接口 | panel_host.py 使用 hybridrsi.control.Board 记录设计、匿名复核和校准进度。主持会话按实际 revision 执行 watch / try / status。 |
| 交付物 | verdict.json、authorization.json、摘要与 implementation/ 下的授权实现。 |

看板负责跟踪与核验，Agent 的组织和运行器的启动由主持环境负责。评审通过不等于设备授权、代码合入或发布。

[看板对接](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/skills/ascend-bench-rsi/scripts/panel_host.py) · [Board 接口](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/hybridrsi/control.py) · [主持控制](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/skills/ascend-bench-rsi/scripts/panel.py)

## D3   HybridAgent · 逐轮评测档案

HybridAgent 按题封存任务、匿名映射、逐案权限、实现和可复核的测量记录，支持跨版本对照。

- **输入来自**　核验精度与收益（归档）
- **输出送往**　修订题库与技能（评测反馈）

| 模块或环节 | 处理与交付 |
|---|---|
| 输入链 | freeze.json、tickets/、binding.json、review/verdict.json、authorization.json 与实现摘要。 |
| 实测链 | implementation/、evidence/、board/ 及 result.json。评审偏好、两案实测状态和性能标签分别记录。 |
| 历史输出 | history/ 保存历史轮次、代码补丁、原始记录和报告。复核时按当时题库、执行器、计时和校准版本还原。 |
| 实例 | 第五阶段按五个场景比较 15 份提案与 20 份评审，在 CPU 分支上预设正常负载和强制路径，再补测错误提示。 |

同一任务的多个评审可共享一组实测。统计独立样本时按任务归组，避免把多份票当成独立工作负载。

[归档复验](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/docs/REPLAY.md) · [第五阶段实测](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/history/HybridInfer-Panel5/report/REPORT.md) · [完整性检查](https://github.com/HiC4Sh1e/HybridAgent/blob/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7/tools/verify.py)

## D4   HybridRSI · 基线建议与性能报告

HybridRSI 把推荐、原始证据与报告分开保留。输出可作为下一轮起点，不直接发布。

- **输入来自**　核验精度与收益（逐场景决策）

| 模块或环节 | 处理与交付 |
|---|---|
| 原始材料 | 每轮保存 plan.json、trial-*.json、decision-*.json 及设备侧原始 JSONL。构建摘要、输入和指标不相容时重新测基线。 |
| 计划结果 | result.json 记录通过情况、失败原因与 recommendation，latest.json 指向该场景最近结果。可兼容的静态计划可用 --resume。离线计划更新基线后需重新筛选。 |
| 复盘与报告 | history 汇总试验，diagnose 分析计数器与设备事件，timeline / matrix_report 形成逐请求时间线、预热与正式结果、对比表和校准误差。 |
| 回到 1.1 | 基线、失败反例、热点和校准版本送回下一轮。常驻方案未通过时切回父方案，独立验收失败时保留基线。 |

31 个 TP8 场景历史报告对应 HybridInfer a45ed0b。后续主线已切换部分子模块，不能直接把旧实测归给新构建。

[实测范例](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/reports/tp8-matrix-20261230/README.md) · [时间线](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/hybridrsi/timeline.py) · [性能归因](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/hybridrsi/diagnosis.py) · [矩阵报告](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/hybridrsi/matrix_report.py)

## 任务方与数据集 · 模型、硬件、负载与 SLO

先锁定要解决的问题、正确性约束和可比输入。相同业务目标可以走引擎实验，也可以考查专家方案。

- **输出送往**　制定实验计划（任务约束）

| 模块或环节 | 处理与交付 |
|---|---|
| 场景与目标 | 模型版本、硬件、请求到达、长度、命中率、精度、延迟 SLO、资源和预算。目标不明时，B1 优先低时延，B>1 优先满足 SLO 后的单卡吞吐。 |
| 固定矩阵 | TP8 矩阵覆盖 6K 至 512K、B1/2/4/8 与混长。常规输出每请求 1,024 枚，指定多批长输出为 32,768 枚。预填按请求进行。 |
| 轨迹输入 | AgentX 是可选数据来源。HybridInfer 的 agentx.py 从 traces.jsonl 提取同会话长度和公共前缀。HybridRSI 的 prepare_agentx.py 另产出 agentx.json，供常驻搜索构造代理 token。 |
| 交接 | 引擎侧用计划 JSON。BenchRSI 固定 task.md、objective.json、公开材料与保密验收集，后者只交给验证方。 |

固定矩阵和轨迹回放分别记录。块哈希可保留复用形态，无法证明真实文本语义质量。

[固定输出矩阵](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/MATRIX.md) · [AgentX 提取器](https://github.com/HiC4Sh1e/HybridInfer/blob/7cafb6ed03dd2c3977fc990627ec180d08f0ece5/hybridinfer/agentx.py) · [常驻回放输入](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/prepare_agentx.py) · [AgentX 数据集](https://huggingface.co/datasets/semianalysisai/cc-traces-weka-062126-256k)

## 知识上游  ·  只读参考 · RSInfer  ·  RedRSI-Serve

HybridRSI 通过 sync_upstreams.py 更新四个参考仓的默认分支，再按需查询本地知识。

- **输出送往**　制定实验计划（知识引用）

| 模块或环节 | 处理与交付 |
|---|---|
| RSInfer | 热重启、状态迁移与提交失败后的回退。 |
| RedRSI-Serve | 实验验收、性能剖析、热切换及 Roofline 成本估算。 |
| mindie-agent | 昇腾工具流程、性能分析与资源部署建议。可选调用本机 MindIE CLI。 |
| DeepInfer | 分块预填调度、序列进度、缓存和预算配置。 |
| 输出 | 只快进同步，写 upstream/sources.json。knowledge 返回来源、路径、提交、摘要与相关片段。 |

每三天需由外部调度器触发。--if-due 在来源未变且上次成功不足 72 小时时跳过。检索不执行上游脚本。

[同步逻辑](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/tools/sync_upstreams.py) · [知识索引](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/hybridrsi/knowledge.py) · [RSInfer](https://github.com/open-agent-infra/RSInfer) · [RedRSI-Serve](https://github.com/redai-studio/RedRSI-Serve) · [mindie-agent](https://github.com/mindie-agent/mindie-agent) · [DeepInfer](https://github.com/deepseek-ai/DeepInfer)

## 后端仓库  ·  执行依赖 · tpot41  ·  vLLM  ·  vllm-ascend

HybridInfer 主线把四个子模块路径固定到具体提交。两个 tpot41 路径来自同一仓库，vLLM 本体由运行环境提供。

- **输出送往**　构建候选执行器（固定源码）

| 模块或环节 | 处理与交付 |
|---|---|
| tpot41 · 单请求 | third_party/tpot41 固定 aeb877d。外部 TPOTEngine 负责预填、连续 KV、T6 草稿验证和双图回放。 |
| tpot41 · 多批 | third_party/tpot41-batch 固定 4a14513。HybridInfer 维护槽、页池、分块和批计划，外部模型与算子执行各层计算。两套 engine 需要分开编译和加载。 |
| vLLM-Ascend | vLLM 0.35.0 加 vllm-ascend 插件 2fc94e5、ascend-dsv41-kernels 算子 6c293e9，提供模型执行和 QLI-CP8 等算子。 |
| 调用边界 | direct 由 HybridInfer 管页号、游标和提交，调用模型执行器。engine 由完整 vLLM 管调度与缓存，作为精度对照。当前两者均为单请求。 |

TP8 正式矩阵使用 TPOT41 路径。固定代码不代表所有组合通过完整模型验收，历史实测须核对当时的源码和动态库。

[四个子模块](https://github.com/HiC4Sh1e/HybridInfer/blob/7cafb6ed03dd2c3977fc990627ec180d08f0ece5/.gitmodules) · [vLLM-Ascend 适配](https://github.com/HiC4Sh1e/HybridInfer/blob/7cafb6ed03dd2c3977fc990627ec180d08f0ece5/docs/VLLM-ASCEND.md) · [tpot41 单请求](https://github.com/HiC4Sh1e/tpot41/tree/aeb877d25baa3c81a566b370575fb8c9cb900557) · [tpot41 多批](https://github.com/HiC4Sh1e/tpot41/tree/4a145135e314c6e5d6e3f7791c70eb47380f2179) · [vLLM](https://github.com/vllm-project/vllm) · [vllm-ascend](https://github.com/HiC4Sh1e/vllm-ascend/tree/2fc94e5c3884358dd86bd8907a4b72ee0dcf17b1) · [ascend-dsv41-kernels](https://github.com/HiC4Sh1e/ascend-dsv41-kernels/tree/6c293e996687e56f7deac5209aae749a43646106)

## 计算资源与运行材料 · 本地 CPU  /  昇腾 950DT × 8

执行资源由主持者按计划提供。设备可用性与本轮实施权限分别确认。

- **输出送往**　执行配对实验（执行环境）

| 模块或环节 | 处理与交付 |
|---|---|
| 本地 CPU | 可完成接口回归、正确性、队列与恢复检查、CPU 配对测量和离线仿真。CPU 任务可直接完成本地验收。 |
| 等待资源 | 使用 cycle --waiting 复盘相符历史，核对候选假设并按需生成仿真排序。只读复盘不启动设备。 |
| 设备就绪 | 按本地预约规则获配昇腾 950DT 八卡，准备驱动、CANN、权重、缓存及匹配的算子构建。运行器负责对照版本和工作量检查。 |
| 输出 | 实际运行环境、构建与设备身份、计时范围、逐卡数据和可审计的原始日志。 |

设备等待和看板等待决策是两个状态。命令参数 --device-ready 不会代替设备预约。

[离线与设备交接](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/OFFLINE.md) · [主持与排队边界](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/MODE_A.md) · [设备计划](https://github.com/HiC4Sh1e/HybridRSI/blob/fb3ded4af4c242996aa2f358f7235b7725636534/MATRIX.md)
