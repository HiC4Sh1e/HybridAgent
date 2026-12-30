# 裁决合同

读取 task.md、objective.json、公共输入与 A.json、B.json。只写 verdict.json，严格使用下列 JSON 键。不得访问父目录和网络。数值均是评审员自己在实测前对本题主指标的预测。分析使用中文。
```json
{
 "bound":"第一性原理推导，工作量、瓶颈和硬件适配性",
 "decision":"A",
 "why":"为何优选，关键反证，长期收益与风险边界",
 "equivalent":false,
 "probabilities":{"A":0.5,"B":0.3,"tie":0.2},
 "plans":{
  "A":{"feasible":true,"permit":"primary","range":[1.0,3.0],"reason":"定量依据与局限","falsifier":"如何推翻"},
  "B":{"feasible":true,"permit":"control","range":[1.5,5.0],"reason":"定量依据与局限","falsifier":"如何推翻"}
 }
}
```

- decision 可为 A、B、tie、reject 或 defer，分别代表单案优选、并列、两案不合格、证据不足。单案优选必须可行并标 primary，另一案只许 control 或 none。tie 要求双方可行，仅可给 control 或 none。reject 与 defer 均不得发放许可。判断机制等效需标 equivalent 为 true 且判 tie，不得凭字句差异评胜负。
- permit 为 primary 才能按批准范围推进实现。control 仅允许在 objective.json 明确准许的隔离环境验证或查阅已存在的历史对照，禁止生产使用。不可行方案必须 none。predict range 两项为主指标的正数下界和上界，同任务单位。若该案确无合理范围，可用 null 并在理由中解释。不得照抄示例。
- 三个 probabilities 仅预测同合同验证的实际 A 赢、B 赢、实质持平三种情况，每项在 0 至 1，总和为 1。测量不足不会计为平局，也不进入概率评分。给出自己真实的不确定性。
