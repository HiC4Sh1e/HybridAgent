# BenchRSI-Design

打开 [报告](report/index.html) 或 [Markdown](report/REPORT.md)。所有内容在本地，不需要服务端。

## 组织新试验

已安装技能后，可以使用以下提示。

> 使用 $ascend-bench-rsi 为当前推理设计问题组织三人盲评。普通专家不加载额外技能，高级专家仅增加 $ascend-serving-eval。评审员使用 $ascend-design-review。先设计后审批，实测接近可接受。分别给出引导证据和评审员校准。最多五轮，不自动合并。

完整步骤在 [操作手册](skills/ascend-bench-rsi/references/panel.md)。需要能分发独立上下文的主持 Agent，Python 控制器不能独立启动模型。新试验使用 skills 中的版本，创建全新目录。已公开的 inputs、rounds、calibration 仅作复盘。先填真实目标，以下命令在本目录执行，PowerShell 示例。

```powershell
$env:PYTHONPATH = (Resolve-Path ../HybridRSI).Path
$env:PYTHONUTF8 = "1"
$lab = "skills/ascend-bench-rsi/scripts"
py -3.10 -B "$lab/panel.py" create study --cap 5 --patience 3 --target 3
py -3.10 -B "$lab/panel.py" status study
```

保留正式专家版。candidates/expert/ascend-serving-eval 是基于两道开发题得到的未验证候选，只用于独立复验。不要同时改动评审员和专家材料。历史五组协议仍可按 references/legacy.md 操作。上轮 BenchRSI 工程及原始技能保留在原处。

## 独立核验

Python 3.10+，完整归档附 HybridRSI 7ed52c6 Python 控制模块。以下命令只重算已有结果和运行小型流程测试，不再调用专家或 NPU。请保持原始换行与目录结构。

```powershell
$env:PYTHONPATH = (Resolve-Path ../HybridRSI).Path
$env:PYTHONUTF8 = "1"
py -3.10 -B tools/audit.py
py -3.10 -B tools/replay_index.py
py -3.10 -B tools/calibrate.py
py -3.10 -B -m unittest discover -s tests -v
py -3.10 -B tools/render_report.py
```

tools/pilot_scripts 保存先导评分器。tools/bench_host.py 是原始计时脚本，依赖首次授权回执，不能覆盖已封存证据。需要重测时在新目录重新评审和授权。正式版采用更严格的 runner.json、source-* 原始日志与 SHA-256 校验，不得混用两个版本的记录。哈希只能发现意外漂移。主持者仍要审查运行器、权限、对照真实性和日志内容。

## 工件与权限

- rounds/host、rounds/index 各包含 public、tickets、review、implementation、board、evidence、result.json。发卷时只提供对应的单个目录。归档中包含隐藏答案，严禁用来发新题。
- calibration 是独立评审员优化试验。diagnosis.json 是共同盲区的分类输入，未做能力上限推断。
- report/summary.json 为按新接受口径重新解释的结果。原看板中的 accepted 表示高级专家获选，新协议中表示相对引导达标。两者都没有发布权限。
- 技能独立包包含完整三件套。需要已有 HybridRSI 的 Python 包。仅在目标环境需要时安装，保留本地有改动的文件。
