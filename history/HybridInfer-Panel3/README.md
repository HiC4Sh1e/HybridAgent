# HybridInfer 第三阶段复验包

打开 [完整报告](report/index.html) 或 [Markdown 版](report/REPORT.md)。本包包含揭盲后的身份映射及隐蔽反例，仅供审计和重放。不要把全目录交给新试验的参与者。

## 目录

- study 保存 HybridRSI 的五个主看板、原始匿名问卷、实施许可和每次观测。extra 为各题的另外三种引导材料。mirror 与 shadow 为两个影子评审版本。readers 是独立读者打乱编号后的材料。records 保存映射和补测。
- old 为原版三项材料。skills 为新专家方法、旧题库和旧评审员的正式对照包。previous 和 challenger 分别为第二阶段和本阶段的候选评审员。未覆盖用户本机的正式技能。
- trigger.json 保留上轮新增问法及条件。build_guide.py 生成独立上下文使用的专家包，默认完整保留旧问题，不命中的追问不会进入提供给专家的材料。触发依据为任务发布者在发卷前声明的负载事实，不是词频匹配。
- source 和 source.zip 为起始 CPU 路径与部分原有测试，HybridRSI 为本地控制代码。integrated 保存实验分支最终 CPU 实现与回归测试的副本。完整提交历史单独用 Git bundle 交付。
- 运行器验证的是审批过的隔离原型。分支上的真实引擎另用分支单测和公开 API 的端到端轨迹验证。两个口径各自保留。

## 使用与核验

下列 PowerShell 命令在解压目录内执行。生成材料要求新的目标目录。不能把已有正式技能目录用作目标。

```powershell
$env:PYTHONPATH=(Resolve-Path ./HybridRSI).Path
$env:PYTHONUTF8='1'
py -3.10 -B summarize.py
py -3.10 -B effects.py
py -3.10 -B render_stage.py
py -3.10 -B build_guide.py ./my-trial/ascend-serving-eval --signals row_change variable_shape
```

可声明的条件为 row_change（补位或撤销）、prefix_fork（前缀分叉）、delivery（交付质量）、variable_shape（变长输入）和 restore（热切换）。如果不传条件则不追加。传入 --old-method 可独立改变专家方法。新评审候选见 [校准文件](challenger/references/calibration.md)，应在单独的评审员上下文中使用，避免让专家看到评审输入或结果。

实验使用 Windows 和 CPython 3.10，Torch CPU 与 NumPy。原始签发记录不可覆盖。新测量须从干净目录按 [三方协议](skills/ascend-bench-rsi/references/panel.md) 重新创建看板并审批。group 一次取三次实测的中位数，保留每一次值和预热。离线复核不重新跑原型。

## 独立复测

在可写的独立解压副本内运行下列命令。service.py 和两项消融会重新生成 records 下同名补测记录，先保留原始压缩包。测量须串行。程序使用实际 Torch CPU 内核，时钟和主机负载会改变观测值。报告中的叙述为此次冻结的结果，重跑不会自动改写这些数字。

```powershell
py -3.10 -B check_guides.py
py -3.10 -B service.py ./integrated
py -3.10 -B queue_ablation.py ./integrated
py -3.10 -B stats_ablation.py
```

在含有起点 49f7d157 的 HybridInfer 克隆中，用以下命令载入单独提供的增量 bundle。第一个命令路径按实际存放位置填写，不需要更改当前检出分支。

```powershell
git bundle verify ../output/HybridInfer-Panel3.bundle
git fetch ../output/HybridInfer-Panel3.bundle refs/heads/bench/panel3-cpu-serving:refs/heads/bench/panel3-replay
git worktree add ../HybridInfer-panel3-replay bench/panel3-replay
```
