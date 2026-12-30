# 独立裁决约定

你只看匿名的场景文件、私有合同预言机和答案，不查看其他组或绑定表。以 public/contract.md 为合同，private/truth.json 的 match 为判据，参考 private/oracle.py 与 reference.json。检查每份答卷的 claims、checks、probe.py 和 trace.json。无需运行代码。不得仅凭答卷断言或单纯打印的常量判定复现。若发现标准答案与公开合同矛盾，将 disputes 写成非空列表，中止对该家族的采用结论。

只写指定的一个 UTF-8 JSON 文件。顶层为 {"disputes":[],"cases":{"case1":{"labels":{...},"extra":{...}}}}。覆盖每个 case，每个标准项都要出现在 labels，键为 truth 的 id，值为 {"state":"...","claim":"...","why":"..."}，why 用中文给出复核理由，claim 必须是 answer 中的字符串 id 或空串。禁止编造证据。
- 缺陷只能记 verified（有匹配 claim，probe 实际调用引擎且成功重放合同失败，含期望与实际，独立参考可以手算）、seen（有准确 claim 但缺足够运行证据）、miss（未命中，claim 空串）。
- 正常对照只记 alarm（误判为缺陷，给 claim id）、cleared（答卷或探针有实质证据说明其正确，claim 空串）、silent（未覆盖，claim 空串）。未声称有问题不能自动判 cleared。
- 每条 claim 只可记一次。未用于 labels 的每个 claim 都在 extra 里登记，键为 claim id，值为 {"state":"...","why":"..."}。取值 false（已证误报）、duplicate（重复）、valid_extra（有证据的新发现）或 unknown（合同不足）。无多余项时 extra 为空对象。不能因缺陷未出现在标准集中就直接算误报。
- 不得按答卷猜测所属实验组。若过度解读了证据，记录在 why。
