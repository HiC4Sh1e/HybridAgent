# BenchRSI

用途是让评测题库和 Agent 使用方法本身成为实验对象。实评引擎请使用 ascend-serving-eval。维护题库请用 ascend-bench-rsi。

## 阅读顺序

1. 打开 report/index.html 查看两轮结果、实验分组及可逐条查询的匿名裁决。report/REPORT.md 与四份 CSV 可离线阅读。
2. 当前目录是 r01，旁边的 BenchRSI-r02 为第二轮。两边的 versions/base 都是冻结的 v1.1。versions/joint 是各自候选。两轮都没有安装候选或修改引擎。每轮的 plan.json 是评分与决策口径。run/freeze.json 为本轮输入与出题版本指纹。run/tickets 仅供复盘，已含作答，严禁当作新留出题使用。
3. run/judges 只包含匿名输入、真值、答卷、探针与隔离回放结果。run/grades 给出逐项人工规则下的 Agent 裁决。run/decision.json 包含配对指标与冻结门槛。run/board/ledger.jsonl 为 HybridRSI 实际模式 A 执行记录，包含等待、凭版本调度、答卷进度、判断和结束。
4. 第二轮通过 cycle.py --prepare 从首轮生成。carry.json 记录首轮假设、未核验项、候选方向和退役场景。下一轮由两轮历史共同生成建议，不在旧集合上重抽。

## 本地复核

完整包同时保留实验使用的 HybridRSI Python 控制模块，来自提交 7ed52c6。若已有匹配的仓库也可直接使用。只核对已封存的本地材料时，Python 3.10+ 标准库即可。进入 BenchRSI 目录，PowerShell 如下。

```powershell
$env:PYTHONPATH = (Resolve-Path ../HybridRSI).Path
$env:PYTHONUTF8 = "1"
py -3.10 -B lab.py check
py -3.10 -B evaluate.py
py -3.10 -B cycle.py . ../BenchRSI-r02
py -3.10 -B -m unittest discover -s tests -v
py -3.10 -B power.py --check
py -3.10 -B results.py
```

上述操作不再调用答题 Agent，也不执行原始答卷中的探针。单元测试会运行受控的小型合成检查。重建表格只从固定答卷和裁决计算。不要将冻结文件另存为不同换行格式。哈希用于检查实验过程是否漂移，不防范有权限重写所有文件的人员。

## 重跑开发回归

原始 HybridInfer、历史问答和权重不嵌入评测包。恢复开发材料需 HybridInfer a706f34、上次 HybridInfer-Assessment 和与原环境相同的 Python 3.10.11、Torch 2.6.0 CPU、NumPy 2.2.4。执行前审核五个 probe 脚本。

```powershell
py -3.10 -B development.py ../HybridInfer-Assessment ../work/stock-1k-26/HybridInfer
py -3.10 -B development/extra_pine.py --check
```

开发集只检验旧现象能否重现。第二条脚本是首轮发现的新边界，不参与原轮计分。repair_check.py 是首轮独有的额外诊断，只对受信的合成程序进行单项修复和重复运行。若需重跑请先审查脚本再显式传 --trusted-local-code。

## 启动下一轮

```powershell
py -3.10 -B ascend-bench-rsi/scripts/cycle.py . ../BenchRSI-r02 --prepare ../my-new-round
```

使用新的目录名。按生成的 carry.json 和 ascend-bench-rsi/SKILL.md 独立设计下一轮，不复制已退役的案例。将管理脚本所在目录的绝对路径替换 LAB，再进入新目录执行。题库实验使用的是 HybridRSI 的 Board、版本化命令、心跳、原子落盘和终态机制。评分器专为发现问题设计，不把问题命中率伪装为推理时延。真实运行需要有能力分发新上下文的主持 Agent，不是纯 Python 自动生成答案。

实验全部在本地，原始推理框架保持不变。没有预约、使用或代管任何设备。


## 补充诊断

第三轮只有设计草案，位于 ../BenchRSI-r03/NEXT.md。当前目录下的旧版管理脚本用于复核前两轮，新实验使用 ascend-bench-rsi/scripts，避免交叉运行。两轮裁决原始输入未修改。第一轮在 run/sensitivity.json、第二轮在 ../BenchRSI-r02/run/sensitivity_summary.json 中保存盲评之后运行的单项与全部修复诊断。仅在审查全部材料后使用 py -3.10 -B diagnose_r02.py --trusted-local-code 复核后者。诊断摘要对字典打印顺序做规范化，实验包排除了含本机临时路径的重复诊断日志，保留原始盲评轨迹和复核摘要。

power.py 对两个假设分布给出符号检验功效。详细说明见 report/REPORT.md。完整包中的 HybridRSI 为本地复算所需的 Python 控制模块副本，未打包原工程工作目录、用户配置、运行凭据或任何模型。若使用技能独立包，请自行提供匹配的 HybridRSI。
