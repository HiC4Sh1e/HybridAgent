# BenchRSI 版本沿革

这是从当时交付的归档依次导入的 Git 历史。标签标识可复核的材料快照，提交时间是本次归档时间。每个标签根目录的 skills 保存当时的组合。旧阶段的提案和候选会一起归档，不能从提交顺序推断正式发布资格。

## 2026-12-30 · benchrsi-panel5

[第五阶段](history/HybridInfer-Panel5/report/REPORT.md)将 M2、M3 与 J3、J4 交叉，预设常规档和强制档，分开检验相同部署策略与底层路径预测。归档 15 份设计、20 份评审、两套独立评分、五次 CPU 分支实现与补测。增加可选 M4、J5 和 J5-ITL，以及不读取候选时延的校准复算器。保留默认三件套和历史导出的内容。

## 2026-12-30 · benchrsi-panel4

完成[第四阶段五轮实验](history/HybridInfer-Panel4/report/REPORT.md)。首次将同机公开原语、每案四档预测、独立算量题和配对实测并列。受控实现暴露了列表子类、写入口重入和类型判等风险，修复保留在独立 CPU 实验分支。实验复验保留 M0、J0 历史基线，新实验继续默认采用 ITL 版，开放 M2 与 J3 复验及 M3 与 J4 候选导出。对照预测、补充消融和只有快路失败时才出现的成本分别归档。

## ITL 独立优化目标

从 c95fbf9 增加 R13 至 R16，原 70 题逐项保留。新增每轮必答 R13、R14，以及逐轮证据复算、J0-ITL 和可选的 J3-ITL 与 J4-ITL。默认导出使用更新后的专家与 J0-ITL。历史版本通过 `--method baseline --reviewer J0` 复原历史三件套，历史主持脚本仍使用归档目录。参见[引导验证协议](skills/ascend-bench-rsi/references/itl-study.md)。未用构造测试判定技能效果。

## 可复核的阶段

| 标签 | 当时的变更与取舍 | 直接入口 |
|---|---|---|
| [servebench-v1.0](https://github.com/HiC4Sh1e/HybridAgent/tree/servebench-v1.0) | 70 道场景题、首轮试评、答题工具与版本检查 | [初版报告](history/v1.0/AscendServeBench/AscendServeBench.md) |
| [servebench-v1.1](https://github.com/HiC4Sh1e/HybridAgent/tree/servebench-v1.1) | 以 HybridInfer a706f34 实评，修订 19 题，保留两版问题与原始证据 | [实评](history/HybridInfer-Assessment/HybridInfer-Assessment.md) · [逐题变化](history/HybridInfer-Assessment/question-changes.csv) · [v1.1](history/AscendServeBench/AscendServeBench.md) |
| [benchrsi-legacy](https://github.com/HiC4Sh1e/HybridAgent/tree/benchrsi-legacy) | 五组对照两轮，分别 15 票与 10 票。两版联合候选未改善预设缺陷召回。r03 只有草案 | [两轮报告](history/BenchRSI/report/REPORT.md) · [r02](history/BenchRSI-r02) · [r03 草案](history/BenchRSI-r03/NEXT.md) |
| [benchrsi-design](https://github.com/HiC4Sh1e/HybridAgent/tree/benchrsi-design) | 增加独立评审、许可与校准。CPU 对照与历史八卡回放分开，允许实质接近 | [先导报告](history/BenchRSI-Design/report/REPORT.md) · [先导技能](history/BenchRSI-Design/skills) |
| [benchrsi-panel1](https://github.com/HiC4Sh1e/HybridAgent/tree/benchrsi-panel1) | 第一阶段 5 轮。形成新版方法、5 道改写题和校准候选 | [报告](history/HybridInfer-Panel/report/REPORT.md) · [变化](history/HybridInfer-Panel/changes) |
| [benchrsi-panel2](https://github.com/HiC4Sh1e/HybridAgent/tree/benchrsi-panel2) | 第二阶段 5 轮。分拆方法与题库贡献，同卷对照评审员。保留错误断言及独立纠错复测 | [报告](history/HybridInfer-Panel2/report/REPORT.md) · [纠错](history/HybridInfer-Panel2/correction) |
| [benchrsi-panel3](https://github.com/HiC4Sh1e/HybridAgent/tree/benchrsi-panel3) | 第三阶段 5 轮。新版方法与旧题、旧评审为基线，增加条件追问与三版评审交叉对照 | [报告](history/HybridInfer-Panel3/report/REPORT.md) · [逐项评分](history/HybridInfer-Panel3/report/grades.csv) · [代码补丁](history/HybridInfer-Panel3/branch.patch) |

## 版本对应

- [v1.1 原题](history/HybridInfer-Panel3/skills/ascend-serving-eval/references/questions.json) 是第三阶段默认题库。历史候选包括 [r01 联合版](history/BenchRSI/versions/joint)、[r02 联合版](history/BenchRSI-r02/versions/joint)、[先导候选](history/BenchRSI-Design/candidates/expert) 和 [第一、二阶段共用版](history/HybridInfer-Panel2/skills)。各自相对 v1.1 的题面变化为 12、8、3、5 道。
- 搭配原题时，[旧专家方法](history/HybridInfer-Panel3/old/ascend-serving-eval/SKILL.md) 与 [新专家方法](history/HybridInfer-Panel3/skills/ascend-serving-eval/SKILL.md) 对应 O0、M0。按已声明的场景追加 [第三阶段实际追问](history/HybridInfer-Panel3/trigger.json) 得到 O1、M1。P 表示完全无技能的基础专家，不能用旧专家方法代替。
- [J0](history/HybridInfer-Panel3/skills/ascend-design-review) 为第三阶段默认评审。[J1](history/HybridInfer-Panel3/previous) 是上阶段候选，[J2](history/HybridInfer-Panel3/challenger) 加强成本与故障链复核。[J3](history/HybridInfer-Panel3/next/ascend-design-review) 与 [收窄后的追问](history/HybridInfer-Panel3/next/trigger.json) 已在第四阶段验证。M3 和 J4 为待验版本。
- [旧维护协议](history/BenchRSI/ascend-bench-rsi) 与 [三方 RSI](skills/ascend-bench-rsi) 有不同的输入、授权和统计口径。原始历史实验必须使用对应目录中的控制脚本复核。

第三阶段五题的双人评分中，M0 得 25.5/30，M1 得 23/30。J2 提出了更多可验证的风险链，但仅两轮有明确的配对性能结果，概率预测未优于 J0。因而第三阶段默认采用 M0 + J0，不能从这五题推断对其他模型与硬件的普遍排序。

## 追问路由

工具 [export_skills.py](tools/export_skills.py) 在发卷之前接受任务方声明的事实。不传条件则保持所选题库和方法不变。可重复传递多个不同条件，重复值只追加一次。

| 负载事实 | --signals 选项 | 关联原题 |
|---|---|---|
| 请求退出、取消或补入 | row_change | B03 |
| 前缀分叉或淘汰顺序变化 | prefix_fork | B04 |
| 分包交付与时延统计 | delivery | R01 |
| 变长、对齐与调度边界 | variable_shape | R09 |
| 加载 KV、恢复或热切换 | restore | S06 |

## 查看任意历史差异

```sh
git tag --list
git diff servebench-v1.0 servebench-v1.1 -- skills/ascend-serving-eval
git diff benchrsi-design benchrsi-panel3 -- skills
git show benchrsi-panel2:skills/ascend-design-review/references/calibration.md
```

[独立包](packages) 中 BenchRSI-ITL.zip 是默认三件套，BenchRSI-baseline.zip 是第三阶段基线。ascend-bench-rsi-skill.zip 对应早期五组协议，Ascend-Panel-Skills.zip 对应三方先导，HybridInfer-Panel-Skills.zip 是第一阶段候选，HybridInfer-Panel3-Skills.zip 同时包含基线、对照、待验稿和生成器。只有各自的技能子目录适合交给相应角色。
