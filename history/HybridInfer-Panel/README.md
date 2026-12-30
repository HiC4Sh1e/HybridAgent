# HybridInfer 三 Agent 五轮评测包

先打开 [完整交互报告](report/index.html) 或 [Markdown 版](report/REPORT.md)。HTML 自带样式，可离线展开两份匿名方案与主评意见。相对链接读取完整目录。完整包供本地复核，包含试验结束后揭晓的角色表和观测，不能直接把全包提供给新实验的参与者。

## 目录与审查边界

- source.zip 和 source 为 HybridInfer 49f7d1579d3db76d651a6b7a96775cd54cb0116e 中的 Python 包与四份 CPU 测试。HybridRSI 为 781af137b63bcace3e076023419769412063b601 中的 Python 模块。
- [原定计划](plan.md)、inputs、study/rounds/r001 至 r005 包含任务、分发目录、匿名设计、裁决、实施、看板和原始观测。excluded 只保存第一次无效收卷资料。shadow 为 R4、R5 的旧评审员平行预测。independent 为 G3 的重新编号副本。
- skills 是本次最后使用的候选组合。ascend-serving-eval 为引导与 70 题，ascend-design-review 为盲评规则，ascend-bench-rsi 是未改的控制程序。[版本变化](report/questions.csv)与 changes 中的差异文件记录修改。尚未正式发布。需要复核基准版可取第一轮高级专家票内的原始材料与 review/rubric。
- 五轮试验的脚本记录覆盖当时目录中全部 Python 文件。archived 保留早轮次尚未投入运行的两个旧脚本，以校验其历史摘要。后加的报告脚本不会改变已封存运行。
- study 下每轮的原始计时在 evidence/source-timings.json，原始判决在 review/verdict.json。参见 [三方协议](skills/ascend-bench-rsi/references/panel.md)。所有实现许可仅供本地验证。没有提交到引擎主线。

## 离线复核

在本目录执行。采样环境为 Windows、Python 3.10.11、PyTorch 2.6.0+cpu 和 NumPy。前五条 Python 命令复核封存并重建统计、表格和页面，不运行候选计时。最后两条执行辅助正确性检查，需 PyTorch。不同机器的浮点状态可能不同。

```powershell
$env:PYTHONPATH=(Resolve-Path ./HybridRSI).Path
$env:PYTHONUTF8='1'
$env:OMP_NUM_THREADS='1'
$env:MKL_NUM_THREADS='1'
py -3.10 -B summarize.py
py -3.10 -B cross.py
py -3.10 -B sensitivity.py
py -3.10 -B assemble.py
py -3.10 -B render_panel.py
py -3.10 -B compatibility.py
py -3.10 -B verify_prime.py
```

原版 CPU 回归可在 source 目录执行以下命令。

```powershell
py -3.10 -B -m unittest discover -s tests -v
```

## 新测量

不能在原看板上再次签发或覆盖回执。若从头重做，在新目录按三方协议创建试验并重新发卷。每题只向参与者提供各自的输入。评审批准后才实施。trial.py 接收新轮次路径并在内部调用 measure.begin，切勿提前重复调用。对应题目的独立执行器是 prefixbench、streambench、deliverybench、snapshotbench、prefillbench。仅在已批准并核验实现与方案一致后执行。封存后再揭晓分组。同机重复的时间不会逐位相同。

原始证据只支持本次 CPU 范围。[下一次实验设计](changes/followup.md)中所列样本与建议未在此次新增轮次。
