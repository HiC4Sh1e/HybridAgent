# 三方方案评测材料

以新方法、原 70 题、原评审员运行时直接使用 skills 下的三个目录。old 是原方法对照。给基础专家的包中只放公共资料与提交格式，另给高级专家独立的 guide。新建上下文的评审员只读匿名设计及自己的评审材料。只有主评有实施许可。主评为空或只许对照时不得自行上线。

## 生成按条件追加问题的专家包

用 Python 3.10 在本目录运行。只在确认任务具有相应工作负载事实后传入条件。省略全部条件时，产物与原题基线完全相同。输入可重复，目标必须是新建目录。

```powershell
py -3.10 -B build_guide.py scratch/ascend-serving-eval --signals row_change variable_shape
py -3.10 -B check_guides.py
```

| 事实 | 选项 | 原题关联 |
|---|---|---|
| 请求撤销或补入 | row_change | B03 |
| 多会话共前缀且会分叉 | prefix_fork | B04 |
| 关注分包与交付统计 | delivery | R01 |
| 异形长度混合或对齐 | variable_shape | R09 |
| KV 重载或热切换 | restore | S06 |

--old-method 单独换回旧专家方法。--refined 使用下一轮待验措辞。条件由发题方事先声明，发卷前生成，专家可说明条件不适用并跳过。无需读取其他组的技能。

## 选择评审员

skills/ascend-design-review 为 J0，previous 为 J1，challenger 为本轮 J2，next/ascend-design-review 为实验后增加算术复核的 J3 待验稿。将所选目录复制为新实验的 ascend-design-review。只改变一项变量或按相同匿名卷面做影子盲评，不能用实测重新改票。J2 的隐蔽风险复核有改善，概率质量尚未通过。保留 J0 正式门禁。不要同时加载设计与评审材料。

本轮条件追问未证明有净收益。建议默认使用未附加追问的基线。next 中的改动仅通过生成或格式检查，须使用未见任务再次对照。流程见 [三方协议](skills/ascend-bench-rsi/references/panel.md)，使用看板需已有 HybridRSI 环境。
