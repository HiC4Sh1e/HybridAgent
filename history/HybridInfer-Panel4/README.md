# HybridInfer 第四阶段复验包

[报告](report/REPORT.md) · [下载后用浏览器打开逐题案卷](report/index.html) · [实施与统计预登记](plan.md) · [实验分支补丁](branch.patch)

本包已揭盲。设计分支、预测、隐藏反例和计时输入均可见，仅供审计。不要把整包分发给新参试者。四组专家、三版评审共 35 份稿件。双人核对记录 70 份。历史实验使用第四阶段之前的 J3 和 M2，新候选存放在 next。未更新默认技能或本机技能。

## 只复核，保留原始数据

从仓库根目录进入本目录。建议在独立工作副本，用 CPython 3.10.11，不要以 -O 运行。控制程序依赖仓库里的默认技能和第三阶段归档的 HybridRSI，单独下载本文件夹无法完整复核。前三条和评分、报告生成不运行历史原型。诊断复算另需 NumPy。

```powershell
Set-Location history/HybridInfer-Panel4
$env:PYTHONUTF8="1"
$env:PYTHONPATH=(Resolve-Path ../HybridInfer-Panel3/HybridRSI).Path
py -3.10 -B index_check.py
py -3.10 -B audit_material.py
py -3.10 -B summarize.py
py -3.10 -B grade.py
py -3.10 -B metrics.py
py -3.10 -B forecast.py
py -3.10 -B verify_cost.py
py -3.10 -B diagnostics.py
py -3.10 -B render_report.py
```

- contracts、inputs、public_cost.json 和 plan.md 保存场景、计费假设与答案。packs 及 extra 分别保存正式技能组合和另外两份引导。dispatch 的后四轮预发稿按内容映射到 study 下的正式看板。
- study/rounds/r00N 保存匿名卷、主评授权、两案原型、逐次测量和封存结果。shadow 存 J0 与 J2。readers 和 locks 存匿名盲核与映射。历史摘要只用于检查材料漂移。
- summarize 重算正式判决和加权预测，grade 复算双人评分，metrics 与 forecast 生成校准统计。verify_cost 复算阈值。diagnostics 重算已存的单项消融区间及同时段原语诊断。render_report 从报告、逐项打分与原稿生成单文件 HTML。不要在原归档运行签发、授权或 run.py。

## 复测代码

source.zip 是 HybridInfer 98e1ef0 的 CPU 子集，integrated.zip 是实验分支 3be08b8 的子集。完整增量见 [branch.patch](branch.patch)，按 [commits.txt](commits.txt) 保留本地提交顺序。在自己的完整实验分支基点可先运行 `git apply --check <补丁绝对路径>`。不要直接对主线应用。下列命令需要 Torch 2.6.0 CPU 和 NumPy。仅在审核代码后的新副本运行，补测会覆盖同名文件，硬件与负载不同会改变时间。

```powershell
$env:OMP_NUM_THREADS="1"
$env:MKL_NUM_THREADS="1"
$env:PYTHONPATH=(Resolve-Path integrated).Path
py -3.10 -B -m unittest discover -s integrated/tests -p test_panel4.py
py -3.10 -B ablate_branch.py
py -3.10 -B diagnostics.py
py -3.10 -B replay_branch.py
py -3.10 -B stress.py
$env:PYTHONPATH=(Resolve-Path ../HybridInfer-Panel3/HybridRSI).Path
py -3.10 -B fallback.py
```

完整 285 项回归在 HybridInfer 完整实验工作树进行，归档子集仅含这次新增的 10 项。fallback 是评审提出的定向反例，stress 另列补充分布，均不得覆盖正式判决。probe.json 是实验时段的独立原语校准，另测时先在副本中保留原件。既有额外探针与限制请读 [前三轮复审](checks/review123.md) 和 [后两轮复审](checks/review45.md)。

## 下一次实验

从仓库根目录运行 `python -B tools/export_skills.py scratch/p4 --method baseline --reviewer J3 --signals delivery --refined` 可复现本轮交付追问。运行 `python -B tools/export_skills.py scratch/p5 --method baseline --reviewer J4 --signals delivery --challenge` 可导出下一版。复测时分别交换一个因素，另预登记正常负载和必须回退的合法输入。新信号按业务场景选取，不向专家发布答案或解盲材料。
