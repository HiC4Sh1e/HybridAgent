# 流式推理的离线结算

在 Python 3.10 中调用 engine.report(calls, traces, clocks, window, limits)，返回字典。输入是一次完整归档，含观察窗前后及排空期间的记录。所有时间与时限均为整数毫秒，所有区间均左闭右开。输入满足以下约定，列表顺序任意。

## 归档

* calls 中每个 Call(key, issued, status, size=1024) 是一个逻辑请求。key 全局唯一，issued 为客户端首次发起时间。size 为目标输出数，定长压测至少 1024，专用短算例允许低至 2。status 取 ok、cancel、error，表示网关终态。ok 也可能缺少部分客户端收包记录。
* traces 的每个 Trace(key, attempt, base, worker, batch, begin, end, offset, count, received) 是一个物理批次中某条流的一次产出。key 对应已登记请求。attempt 从 0 开始表示同一请求内的尝试编号，每次尝试以固定的逻辑下标 base 续传，初次为 0。offset 是尝试内从 0 起的偏移，count 为正。各次尝试内按生产顺序连续产出，重试可从已有前缀内任意位置开始，可与先前尝试并行、提前中止或改变分块。相同逻辑下标的内容一致，所有输出范围都在 [0,size) 内。
* (worker, batch) 唯一标识一次计算，同批的所有行起止时间相同，批内每个 (key,attempt) 最多一行，无重复采集。begin < end 是服务端时钟读数，分别加 clocks[worker] 后转成客户端时间。每个 worker 可在多条执行流上并发跑不同批次，允许嵌套和起止时刻相同。一个尝试可跨批次和 worker。received 为客户端完整收到此块的时间，不早于换算后的 end。None 表示无收包记录。网络可乱序，重试发起后旧尝试收包仍有效。

## 请求统计

window 为 (L,R)，L < R。submitted 计首次发起在窗内的所有逻辑请求。samples 只含这些请求，以 key 为键。仅 ok 且收包覆盖完整目标的请求计入 finished，其余样本值为 None。

客户端把每块映射到 [base+offset,base+offset+count)，保留已收到的全部逻辑位置，每个位置只展示一次。此前缀有空洞时缓存后续位置。每个收包时刻结束时，立即展示从 0 起连续可用前缀中新增长的所有令牌。跨窗继续处理直至归档结束。

完整样本值为三元组，依次为首次展示减 issued、相邻令牌展示时间差的 P99、末次展示减 issued。差值共 size-1 个，同一时刻内也计零。所有 Pp 取升序第 ceil(p*n/100) 个，从 1 编号，空总体取 None。p95_ms 为所有完整样本第三项的 P95。

limits 是与样本同序的三个上限。qualified 为完整且三项分别小于等于对应上限的请求数。pass_rate 为 qualified / submitted，无提交时为 None。good_tps 是这些达标请求的 size 总和除以窗口秒数。

## 服务端统计

使用整个归档，独立于请求入窗与否、终态、重试和收包情况。generated_tps 为换算后 end 落在窗内的每一行 count 之和除以窗口秒数，重复计算的令牌照计。worker_ms 为各 worker 在窗口内执行计算的毫秒数之和。每个 worker 在任意时刻只要至少一个批次运行即计忙，跨 worker 分别累加。
