# BenchRSI 第五阶段 · HybridInfer 交叉实验

[详细报告](report/REPORT.md) · [离线交互案卷](report/index.html) · [预登记](plan.md) · [补充判据](secondary.md) · [实现提交](commits.txt)

五题每题两档主负载，P 为无额外引导的专家，M2 与 M3 使用同版 70 题及不同追问。J4 负责实施许可，J3 只投影子票。每题相同 P 参与两个配对，复用同一批实测。轮次在五题后停止。公开材料已揭盲，切勿直接交给新实验的评审员。

## 只复验历史

使用完整 HybridAgent 仓库，CPython 3.10.11，标准库即可复算统计。建议先在临时副本中运行。不要使用 Python 优化模式，校验依赖断言。以下从仓库根目录开始。

```powershell
$env:PYTHONUTF8="1"
$env:PYTHONPATH=(Resolve-Path history/HybridInfer-Panel3/HybridRSI).Path
py -3.10 -B tools/verify.py
Set-Location history/HybridInfer-Panel5
py -3.10 -B verify.py
py -3.10 -B calibration_stats.py
py -3.10 -B readers.py grade
py -3.10 -B score.py
py -3.10 -B compare.py
py -3.10 -B transfer.py
py -3.10 -B render5.py
```

后五条命令按顺序再生报告数据和 HTML，不采集新的计时。回到仓库根目录执行 `python -B tools/verify.py` 检查字节一致性。已封存的原始日志独立于再生表格。归档阶段的 campaign.py、guard.py 与 run.py 仅用于追踪原流程，不能把历史工作目录直接当作新一轮继续签发。

## 验证集成快照

从本目录使用 PyTorch 2.6.0+cpu、NumPy 2.2.4，无需模型权重和昇腾设备。

```powershell
$env:OMP_NUM_THREADS="1"
$env:MKL_NUM_THREADS="1"
$env:PYTHONPATH=(Resolve-Path versions/r005).Path
py -3.10 -B -m unittest discover -s versions/r005/tests -p test_panel5.py
```

在副本中另行执行 `python -B stress.py` 和 `python -B matched.py` 会覆盖补测原始时间文件，受本机环境影响。两者使用 r005。完整分支回归在 HybridInfer 实验工作树进行，见 [regression.log](regression.log)。若有 3be08b820a663cdb641d7dd79938fdbf65d4955a 的干净副本，可在该副本先运行 `git apply --check <绝对路径到branch.patch>`，再用 `git apply` 应用。没有该分支时可直接使用归档的局部快照。补丁未包含整个 HybridInfer 仓库。

## 证据定位

|路径|内容|
|---|---|
|contracts、inputs、prices.json、anchors.py|含答案的合同、实际公共材料、独立单价与测量方法|
|packs、drafts、locks|逐题技能、独立专家材料及摘要记录|
|study/rounds/r001 至 r005|P 与 M3 的主试、J4 评审、批准、实测、控制看板|
|cross、shadow|P 与 M2 的对照以及两组 J3 影子评审|
|readers、rubric.md|两份匿名盲核、逐项理由及量表|
|study/rounds/r00N/evidence/source-log.json|未聚合的同窗锚点、AA 与实际样本、探针、时间和版本|
|source、versions|原始局部快照和每轮 git archive，压缩文件注释为引擎提交|
|format|仅处理非转义换行的原始交卷|
|report、next|再生统计、独立补测及待验证的 M4 与 J5|

## 重新导出技能

从仓库根目录选择一个信号。M3 对应 `--challenge`，M2 对应 `--refined`，M4 对应 `--recheck`。与 J3、J4、J5 可独立交叉。默认导出仍为 ITL 版。

```sh
python -B tools/export_skills.py scratch/p5 --method baseline --reviewer J4 --signals restore --challenge
python -B tools/export_skills.py scratch/p6 --method baseline --reviewer J5 --signals restore --recheck
python -B tools/export_skills.py scratch/p6-itl --method new --reviewer J5-ITL --signals delivery --recheck
```
