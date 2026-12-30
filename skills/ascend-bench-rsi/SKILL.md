---
name: ascend-bench-rsi
description: 用 HybridRSI 持续校准昇腾推理服务的评测题库与 Agent Skill。适用于设计新题、对比版本、独立盲评、查误报漏报、安排下一轮验证。评测对象是问题和方法本身。
---

# 评测题库的迭代与验证

先确定任务是评测引擎还是评测方法。面向引擎时使用 ascend-serving-eval。优化评测本身时，用本技能。工作目录是本轮实验根目录。以下用 LAB 代指本技能 scripts 目录的绝对路径，Python 3.10 以上，使用经核验的 HybridRSI。先查已安装包或将其仓根加入 PYTHONPATH。基准版本 7ed52c6。工具只控制流程与评分，主管 Agent 负责组织独立作答和裁决。

## 先分开两种实验

- 开发轮只用已公开的失败、误报和新发现。按触发条件、受损不变量、实际证据和复测成本归并。先查数据不足、环境故障、合同歧义，只有引导本身有问题才改题。每个候选给出一个可被推翻的假设、适用负载、应消除的错误、可能退化与回退方式。固定模型、执行语义、题号和优先级，其他变化另立实验。
- 验证轮采用未见场景族。案例作者不看候选、答案或旧项目实现。评价者不写题。禁止按中途成绩补换样本。历史测试已经用来改题时不能作为新证据。先阅读 [验证协议](references/protocol.md)。
- 沿用上一轮时从旧实验目录执行 `python LAB/cycle.py . --prepare ../next`。多轮要按时间传入所有实验目录，保留旧证据。进入新目录，按 carry.json、NEXT.md 完成流程。第一次从 [计划模板](references/plan.json) 复制协议、instructions.md、JUDGE.md，填入执行环境标识 execution_id，提供 versions/base 和 versions/joint 两份完整的独立技能及新案例。不要将审稿、裁决、题目答案或外部源码发给作答者。

## 持续主持一次实验

1. 执行 `python LAB/lab.py freeze`。只在冻结前改输入。核对受试者看不到答案、无同源样本跨组。工作目录含原件，强隔离需求下仅分发单个 ticket 文件夹至受限环境。工具不提供安全沙箱。
2. 启动 `python LAB/host.py . 3600`，立即另开会话运行 `python -m hybridrsi agent watch run/board`。按 waiting 的实际 revision 提交 `python -m hybridrsi agent try run/board joint --revision N --why "本轮可证伪假设"`。若无法进入验证，停止并保留失败证据。不得虚构 Agent 响应。
3. 每张票用一个全新上下文、相同模型和预算。告诉 Agent 只读分配目录中的 instructions.md 和输入，只写本目录 answer.json、probe.py，已约定修复诊断时另交 regression.py。按 `python LAB/lab.py status` 顺序交付，轮询看板。遇环境失败先定位，保留首个原始记录，缺失不得以其他组代填。
4. 完成后 `python LAB/lab.py check`，先人工审查可执行材料。在可信本地目录运行 `python LAB/review.py --trusted-local-code`。将 run/judges 下每个场景族连同 JUDGE.md 分给独立裁判，先创建 run/grades 目录，将裁决存到 run/grades/族名.json。裁判不接触分组、答题指导或运行目录。保留争议。
5. 执行 `python LAB/evaluate.py`，跟踪 watch 到终态，核对 worker 退出码和 run/decision.json。再执行 `python LAB/cycle.py .`。第二轮起按时间传入全部轮次目录，例如 `python LAB/cycle.py ../round1 .`。比较主效应、交互、严重漏检、误报与沉默，给出下一轮一个明确改变。不得因某项消融偶然得分最高就替换主候选。

## 何时停下

材料无效时停止评分。未过门槛保留原版。第一次达标转入同版全新独立复验。连续三轮未通过换假设，五轮停下复盘。候选通过两次独立验证后，再做实际工程迁移与权限复核。不得自动更新生产技能或合入引擎。若确需改变 HybridInfer，使用独立分支，在取得用户合入许可前保留为候选。

## 可选的修复验证

如果本轮还要检验回归测试能否发现修复，先按 [验证协议](references/protocol.md) 配置所有组的共同输入与私有修复清单。核对原始评分后，显式运行 `python LAB/sensitivity.py --trusted-local-code`，记录单项修复的敏感性与全部修复后的断言方向，再人工检查失败原因。保持原始分数不变。
