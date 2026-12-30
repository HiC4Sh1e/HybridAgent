# HybridInfer 第二阶段五轮三 Agent 试验

[交互报告](report/index.html) · [完整文字报告](report/REPORT.md) · [下一步建议](recommendations.md)

HTML 可本地直接打开，每题均可展开四份设计、双读者评分与两份裁决。若需跳转相对路径，请解压完整包。全包含已解盲材料，不得当作新实验的参与者输入。

## 材料

- source 和 source.zip 是 HybridInfer 49f7d157 的本地 Python 快照。HybridRSI 为 781af137 的 Python 模块。old 为上轮开始版本，skills 为上轮最后的候选版。两者原样保存，不做安装。
- study/rounds/r001 至 r005 为主三方，review 中 A、B 已随机编号，implementation 为获批实现，evidence 为测量，board 为 HybridRSI 状态。extra 为两份只评设计的对照，shadow 为旧版同卷预测。readers 放重新编号的答卷和评分，records 保存映射、摘要及补充证据。
- [计划](plan.md)、inputs 和 hidden 记录角色、合同与隐藏检查。旧版与新版评审对同一对提案发言，只有主评能签发实施许可。原试验的原始文件保持只读。R5 初始计数断言有误，correction/r005 是同一次审批下的独立纠错复测，不是新一轮。两个目录的实现和授权摘要相同。
- trial 运行器在 R1 之后采用 test_ 前缀以免与标准库 queue 冲突。R1 的原文件另存 run_r1.py，后续为 run.py。repair_r5.py 仅用于创建一次性纠错材料，run_delta.py 仅用于该纠错。不要重发原始回执。
- auxiliary evidence 包括 additional.py 的三项补验、counterexample.py 的 R1 计数、rotation.py 的 R3 模型变更、frequency.py 的 R4 扫描、typesafe.py 的 R5 非法输入。stability.py 是三个未定场景的补测。原始计时依赖机器及进程状态，不能保证重复值完全相同。

## 离线复核

在解压出来的 HybridInfer-Panel2 目录执行下列 PowerShell 命令。仅从留存数据重建，会核对两套授权、五个看板、三套版本的分发、配对、旧评及 40 张匿名评分表，不执行推理。

```powershell
$env:PYTHONPATH=(Resolve-Path ./HybridRSI).Path
$env:PYTHONUTF8='1'
py -3.10 -B summarize.py
py -3.10 -B verify_extras.py
py -3.10 -B render_stage.py
```

需要重新测量时，使用全新目录与 [三方协议](skills/ascend-bench-rsi/references/panel.md) 重新发卷审批。使用 CPython 3.10、Torch CPU、NumPy。先核验获准方案与实现一致，才执行对应适配器，运行器自带 begin。不得把上轮旧票当新审批。交付包为本地实验记录，含角色映射、原始脚本及本地主机路径，不作为公开发布包。
