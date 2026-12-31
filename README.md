# HybridAgent · BenchRSI

面向单模型、单一昇腾硬件的推理服务设计与评测。用场景问题引导专家给出方案，通过独立盲评、实施许可和实测复核，分别改进专家方法、题库和评审员。

[下载默认三件套](packages/BenchRSI-ITL.zip) · [浏览 74 道题](docs/questions.md) · [版本沿革](EVOLUTION.md) · [第五阶段完整报告](history/HybridInfer-Panel5/report/REPORT.md) · [第四阶段完整报告](history/HybridInfer-Panel4/report/REPORT.md) · [第三阶段完整报告](history/HybridInfer-Panel3/report/REPORT.md) · [数据与复验](docs/REPLAY.md)

**[RSI 全流程图](docs/rsi-flow/README.md)** · [模块输入输出与源码](docs/rsi-flow/MODULES.md) · [下载交互版](https://github.com/HiC4Sh1e/HybridAgent/raw/refs/heads/main/docs/rsi-flow/out/RSI.html) · [完整资料包](packages/RSI-Flow.zip)

从方案盲评到引擎实测，查看 HybridAgent、HybridRSI 和 HybridInfer 如何协作，以及实测结果如何用于下一轮优化。

## 从哪里开始

| 目标 | 入口 | 交付 |
|---|---|---|
| 从零搭建或评测推理服务 | [ascend-serving-eval](skills/ascend-serving-eval/SKILL.md) | 按工作负载选题、可证伪的设计、回归证据 |
| 独立评审两份匿名方案 | [ascend-design-review](skills/ascend-design-review/SKILL.md) | 成本推导、风险反例、概率预测、实施许可 |
| 组织三 Agent 及评测集自身的 RSI | [ascend-bench-rsi](skills/ascend-bench-rsi/SKILL.md) | 有限轮次、材料隔离、审批、配对测量、校准与停止决策 |

**新实验默认使用 ITL 独立目标版专家和 J0-ITL 评审员**。R13、R14 每轮必答，R15、R16 分别追查策略变化和尾延迟。按 [逐轮证据](skills/ascend-serving-eval/references/itl.md) 独立判定 ITL、模型单轮和 TPOT。通过 [后续五轮试验](skills/ascend-bench-rsi/references/itl-study.md) 评估引导效果，当前仅有[构造测试](tests/test_itl.py)，尚无盲评效果结论。[第三阶段基线](packages/BenchRSI-baseline.zip) 原样保留。

## 第五阶段

[五轮交叉复验](history/HybridInfer-Panel5)使用相同的正常与强制负载检查 M3 条件追问和 J4 评审。15 份方案选择同一分流策略。M3 六项盲核 23/30，M2 为 19.5/30。J4 的耗时预测误差中位数由静态 13.74% 降至同窗 5.39%，延迟一组为 5.26%。额外补测发现误提示、替换颠簸和不可压缩输入会逆转收益。结果只覆盖 CPU 组件。见[完整报告](history/HybridInfer-Panel5/report/REPORT.md)和可下载后离线打开的[交互报告](history/HybridInfer-Panel5/report/index.html)。

复现实验使用 `--method baseline --reviewer J4 --signals restore --challenge`。下一轮可尝试 `--method baseline --reviewer J5 --signals restore --recheck` 或 74 题的 `--method new --reviewer J5-ITL --signals restore --recheck`。候选仍需新任务验证。

## 第四阶段

[第四阶段复验包](history/HybridInfer-Panel4) 覆盖 5 个独立场景、20 份设计、15 份评审、10 个 CPU 原型与实验分支补丁。主评 J3 的加权耗时预测绝对百分比误差中位数为 11.94%。强制触发调度回退时，4,096 行的小表交换方案比后缀表少用 77.53% 的时间。该补测只适用于特定输入。

```sh
python -B tools/export_skills.py scratch/panel4 --method baseline --reviewer J3 --signals restore --refined
python -B tools/export_skills.py scratch/candidate --method baseline --reviewer J4 --signals restore --challenge
```

第一条导出本轮使用的 M2 和 J3。第二条导出下轮待验的 M3 和 J4，含 [成本复算脚本](history/HybridInfer-Panel4/next/ascend-design-review/scripts/cost.py)。两条命令均基于实验时的 70 题，仅加载恢复追问。若要在 74 题新实验中使用候选，选择 `--method new --reviewer J4-ITL --signals restore --challenge`。新任务应独立判定触发条件，历史揭盲材料仅供复验。

## 五分钟运行

需要 Python 3.10 或更高版本。下列命令从仓库根目录执行。查看题目、导出技能和校验历史不需要昇腾设备或下载模型。

```sh
python -B skills/ascend-serving-eval/scripts/bench.py ask --required
python -B skills/ascend-serving-eval/scripts/bench.py ask --ids A05,A01,A03,A08
python -B skills/ascend-serving-eval/scripts/bench.py init --out scratch/audit/record.json
python -B tools/verify.py
python -B -m unittest discover -s tests -v
```

在 record.json 填写 scope 和每题 criterion，保留所有题目的 pending 状态。测试前将填好的记录另存为同目录的 plan.json。随后只更新 record.json，填入实际观测与证据，再执行下列命令。刚生成的空表、未覆盖场景和受阻项不能作为通过证据。

```sh
python -B skills/ascend-serving-eval/scripts/bench.py check scratch/audit/record.json --plan scratch/audit/plan.json --all-questions
```

把 [skills](skills) 中的三个子目录放入 Agent 客户端的技能目录即可识别。已有同名技能时，先导出到新目录对比。组织盲评时按角色单独发放，基础专家只接收公共任务和交付合同。不要让专家访问评审材料或整个历史库。

## ITL 验证范围

以相同的单份 TPOT 文本充当全部 P0 的证据，第三阶段的 `check --full-review` 退出 0，新版退出 1 并列出 R13、R14。这个实验只检验工具能否发现缺失的逐轮证据。12 项 CPU 测试另覆盖净产出掩盖退化、等待缩短掩盖模型退化、草拟加速掩盖目标模型退化、P99、真实加速、分包和计数守恒等。不能据此推断真实模型时延或 Agent 引导效果。

## 选择实验版本

```sh
python -B tools/export_skills.py scratch/itl
python -B tools/export_skills.py scratch/baseline --method baseline --reviewer J0
python -B tools/export_skills.py scratch/expert-only --method new --reviewer J0
python -B tools/export_skills.py scratch/j3-itl --reviewer J3-ITL
python -B tools/export_skills.py scratch/old --method old
python -B tools/export_skills.py scratch/asks --signals row_change variable_shape
python -B tools/export_skills.py scratch/risk-review --reviewer J2
python -B tools/export_skills.py scratch/next --method baseline --reviewer J3 --signals restore --refined
```

默认导出包含 74 题、七项必答和 ITL 评审规则。试验可选择 J3-ITL 与收窄追问。用同一版主持程序对照不同专家和评审员，历史包只提取相应角色目录。详见[新旧版本与发卷方式](docs/REPLAY.md#发起新实验)。

每条命令生成一套独立的三项目录，不覆盖已有路径。最后一条用于获取待验稿。正式比较时每次只改变一个因素，或预先登记好交叉对照。详见 [触发条件与版本映射](EVOLUTION.md)。

## 组织一次三方实验

主持者先固定目标、任务、预算与隐藏验收样本。两位专家使用同模型、同预算和独立上下文，只有高级专家获得评测技能与题库。评审员只读匿名 A/B 方案和公开合同，签发裁决后才可实施。落选方案必须有独立对照许可。实质接近可以接受，噪声太大时保留未定。

> 使用 ascend-bench-rsi 组织一次三方盲评。先明确真实负载、正确性、SLO、允许范围和计时边界，再让两名专家独立设计。评审后按授权实测，分别评价专家引导和评审校准。最多五轮，不自动发布。

看板使用 [HybridRSI](https://github.com/HiC4Sh1e/HybridRSI) 的 Python 控制模块，已附带实验对应版本。按 [运行与复验手册](docs/REPLAY.md) 配置环境，再执行 [三方操作协议](skills/ascend-bench-rsi/references/panel.md)。实际盲评需要能启动独立上下文的主持者，脚本负责分发、审批和证据核验。

## 评测集与证据

[机器可读题库](skills/ascend-serving-eval/references/questions.json) 共 74 题，其中 P0 有 35 题、P1 有 34 题、P2 有 5 题。七道必答题覆盖 KV 卸载与加载、PD 分离的场景取舍、时延尾部、每轮耗时与投机净交付、ITL 独立判定、固定计划对照、单卡达标吞吐与利用率。允许用实际场景和证据说明某项机制无需引入。

| 题组 | 题数 | 题组 | 题数 |
|---|---:|---|---:|
| A 从零构建与验收 | 8 | B 基础服务场景 | 14 |
| R 框架开销与主机设备协同 | 16 | P 并行策略与调度 | 10 |
| G 模型图与算子 | 10 | S 商业服务与发布 | 10 |
| E 从提交记录学习优化 | 6 | 合计 | 74 |

[历史目录](history) 收录原始两版、HybridInfer 实评、五组对照、三方先导与四阶段 20 轮实验。历史答卷、隐藏检查与映射均已解盲，只供复盘。新实验另选未见任务。设备侧推理速度必须另行实测。

[来源与摘要](provenance/sources.json) 记录原始包和发布副本的差异。仓库保留历史脚本、测试与原始换行，以便核对签发和实验结果。新增实验建议写入独立的 runs 目录。
