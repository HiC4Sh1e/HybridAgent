# 热恢复中 CPU KV 页加载速度与完整性

服务热重启使用现有 JSON 版本。只能替换 snapshot.py 的 unpack_page(data, template) 实现，不许改序列化格式或绕过检查。仅考虑本地 CPU，template 为常规 contiguous torch Tensor，支持 float32、float16、bfloat16；data 是 pack_page 输出的 ASCII 字符串或合法字节串，可能被破坏。有效数据必须字节级一致、连续可独立写入且与模板无别名，非法 base64、长度不符、任意 NaN/Inf 必须拒绝，不能损害旧状态。未知 dtype 要能退原始路径。允许 Python 标准库、Torch、NumPy。本题不允许缓存内容，不改引擎接口。按 FP32、FP16、BF16 和常规小页、长窗口大页组合等权。policy 填 {}。除页级差分外需说明如何在真实 Engine 恢复后检查可继续交付。

所有文件是实际引擎快照，只研究 CPU 分支。允许评审后两案在隔离 CPU 环境做对照。评审前不实施，不显示身份、题号或引导来源。模型推导及实测不能外推至设备。两案须给出一个可执行的明确设计和验证要点，JSON 以 1200 个字符为软目标。主指标为 unpack_us（微秒/页，低者优），至少 18 对交替顺序，取中位数，实质等价带 ±5%。未有运行参数标定的绝对时延不用虚构。
