# 运行与复验

## 第五阶段

按[第五阶段复验](../history/HybridInfer-Panel5/README.md)核对两组专家配对、20 份评审、同窗价格、AA 和各轮实现。可单独复算 320 条四点预测，再打开[交互案卷](../history/HybridInfer-Panel5/report/index.html)逐题比较。补测重新计时应使用副本。

## 环境

在克隆后的仓库根目录启动。历史验证使用 CPython 3.10.11。题库和三方看板使用标准库与已附带的 HybridRSI 控制模块。部分补测和第三阶段 effects.py 还需 Torch 与 NumPy，原实验为 Torch 2.6.0+cpu、NumPy 2.2.4。未附模型权重、账户配置或设备使用规则。

```powershell
$env:PYTHONPATH=(Resolve-Path history/HybridInfer-Panel3/HybridRSI).Path
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONUTF8='1'
$lab='skills/ascend-bench-rsi/scripts'
python -B tools/verify.py --all-guides
python -B "$lab/panel.py" status history/HybridInfer-Panel3/study
```

Linux 和 macOS 也可在根目录设置环境。

```sh
export PYTHONPATH="$PWD/history/HybridInfer-Panel3/HybridRSI"
export PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1
lab=skills/ascend-bench-rsi/scripts
python -B tools/verify.py --all-guides
python -B "$lab/panel.py" status history/HybridInfer-Panel3/study
```

导出包不含 HybridRSI 的 Python 运行时。单独使用时将上述 PYTHONPATH 指向随仓库归档的目录，或使用已验证的 [HybridRSI](https://github.com/HiC4Sh1e/HybridRSI) 检出。避免在冻结材料中写入 Python 缓存。核验脚本会检查原始文件与发布摘要、题目 ID、七条必答、默认导出、匿名发卷结构和三套历史看板。--all-guides 额外枚举 128 组生成配置，不重跑推理。

## 发起新实验

新实验使用当前仓库的主持脚本和新目录。默认命令和 Python 的 `export(target)` 均提供 74 题、ITL 专家、J0-ITL 评审员及更新后的 RSI 协议。对照时显式指定方法和评审员，历史观察或旧工单不可当作本轮结果。

| 用途 | 命令行参数 |
|---|---|
| 新版专家与新版 J3 规则 | `--method new --reviewer J3-ITL` |
| 仅更换评审员，保留新版专家 | `--method new --reviewer J3` |
| 复原旧专家、旧主持包和原始评审员 | `--method baseline --reviewer J0` 或 `--method baseline --reviewer J3` |

历史 Python 调用 `export(target, reviewer="J3", ...)` 省略 method 时保留原封存包。命令行默认总是 new。新 Python 代码如需单独对照原 J3，显式传 `method="new"`。复原历史发卷时沿用原 signals 和 refined，保持旧包摘要不变。

先在仓库外或 scratch 下准备全新的输入目录，仅包含 task.md、填写完成的 [objective.json](../skills/ascend-bench-rsi/references/objective.json) 和 allow 中列明的公共文件。不要将历史答案、期望结果或私有验收样本放在这个目录。

```sh
python -B tools/export_skills.py scratch/active
python -B "$lab/panel.py" create runs/study --cap 5 --patience 3 --target 3
python -B "$lab/panel.py" start runs/study scratch/input scratch/active
python -B "$lab/panel_host.py" runs/study/rounds/r001 2400
```

最后一条启动有时限的看板。另开终端并设置相同环境，用 `python -B -m hybridrsi agent watch runs/study/rounds/r001/board` 取得真实 revision。按照 [完整协议](../skills/ascend-bench-rsi/references/panel.md) 提交假设、分派两张票、封存匿名 A/B、独立评审、批准、采集与核验。每个新上下文只提供对应角色目录。文件结构校验不能代替进程、账号或上下文隔离。实验中止后保留看板和证据，不覆盖旧回执。

## 离线复算历史

先在临时目录创建独立工作副本，再执行各阶段 README 的复算命令。冻结资料中的脚本会对原始目录结构、内容和摘要作一致性检查。重新计时应另起试验。

| 复核内容 | 入口与依赖 |
|---|---|
| 两代题库 | [v1.0](../history/v1.0/AscendServeBench) 与 [v1.1](../history/AscendServeBench) 内执行 `python -B -m unittest discover -s tests -v` |
| HybridInfer 初评 | [初评报告](../history/HybridInfer-Assessment/HybridInfer-Assessment.md) 与 [两版检查输出](../history/HybridInfer-Assessment)，历史记录存在未通过和受阻项，预期返回码为 1 |
| 五组对照 | [BenchRSI](../history/BenchRSI/README.md) 的 r01/r02 复核与 [三方先导](../history/BenchRSI-Design/README.md)，使用相邻的 [控制模块](../history/HybridRSI) |
| 第一阶段 | [原始脚本与复核](../history/HybridInfer-Panel/README.md)，含无效收卷记录、敏感性分析和独立检查 |
| 第二阶段 | [原始脚本与复核](../history/HybridInfer-Panel2/README.md)，原始 R5 与纠错复测属于同一轮 |
| 第三阶段 | [原始脚本与复核](../history/HybridInfer-Panel3/README.md)，主实验使用 summarize.py，补测复核用 effects.py，页面用 render_stage.py |

第一阶段至第三阶段均采用 HybridInfer 49f7d157 和 HybridRSI 781af137 的实验子集。早期五组和三方先导使用 HybridRSI 7ed52c6 的控制模块。参考 [HybridInfer](https://github.com/HiC4Sh1e/HybridInfer) 与 [HybridRSI](https://github.com/HiC4Sh1e/HybridRSI)。第三阶段保留验证分支的 [提交清单](../history/HybridInfer-Panel3/records/commits.txt)、[增量补丁](../history/HybridInfer-Panel3/branch.patch) 和 [集成副本](../history/HybridInfer-Panel3/integrated)。这里归档评测上下文，不向引擎仓库发布或合入分支。

## 归档约定

- [来源索引](../provenance/sources.json) 列出 8 套完整原始交付包及 6 套独立技能包的文件数与 SHA-256。完整包以解压目录保存。两个早期实验包中相同的 16 个控制模块共享一个路径。独立技能包保留原始压缩文件。另有从当前 skills 生成的 BenchRSI-ITL.zip。
- [分包清单](../provenance) 保留原件逐文件摘要。7 份报告文本中的设备别名已泛化，发布版的摘要另列。测量、票据及封存文件未改签。第二阶段保留历史异常栈里的通用项目目录，避免改变关联的签发摘要。旧包中本地复核的使用说明按原样保留。重复诊断日志没有进入原始交付包，保留其汇总。
- 在 CPython 3.10.11 的独立副本中核过早期 115 项单测、25 张历史答卷和三阶段共 15 轮看板。三阶段离线复算的 2,698 个文件与发布副本逐字节一致。首次实评留下的业务问题不因归档复核通过而消失。
- 这些历史材料已解盲，包含评审、角色映射、测试反例与揭示后的答案。不要将历史快照当成未见测试集，不要直接执行未经审阅的历史提案。历史校验值可发现意外漂移，不能证明作者身份。

## 第四阶段追加实验

[复验包](../history/HybridInfer-Panel4/README.md) 记录以第三阶段实验分支 98e1ef0 为起点的新五轮试验。控制模块复用第三阶段 HybridRSI，使用与第三阶段相同的控制脚本，发卷内容按实验时 70 题恢复。运行 tools/verify.py 可同时核对四阶段看板状态和新技能导出。新实验保留独立的 [逐文件摘要](../provenance/HybridInfer-Panel4.json)，与最初导入的历史包清单分开维护。计时结果依赖机器，摘要只验证归档内容。
