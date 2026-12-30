# 实验 C　DS41 单请求预填与多批解码独立评审

审查对象为 `work/stock-1k-26/HybridInfer` 快照，模型 DeepSeek-V4.1-Flash-1017，目标 Ascend 950DT × 8、TP8、HCCL。入口 `hybridinfer/core/factory.py:7–19,30–49` 选 `ds41/ascend950`，调用方负责八进程同序执行。下文 R、K、P、L 分别指 `hybridinfer/backends/ascend950/` 下的 `ds41_runtime.py`、`ds41.py`、`ds41_pages.py`、`ds41_slots.py`，行号从 1 开始，槽号从 0 开始。默认池按每卡 298 页、每页 16 MiB 计，位置数 1,048,576，扣除 1,024 系统位置和 8 个保护位。未假定生产时延门槛。

自由检查先沿 `infer → prepare_chunks → reset → first → packet → reducer.check → return` 追踪正常路径，再追踪计划拒绝。先记下三条反例假设，即迟拒绝污染句柄、合法控制字夹带非法输出、诊断异常打断双缓冲。读题后按同一输入只改计划、包内容或诊断行为，再检验快照原子性、单槽失配隔离、槽位置换与最坏接受进度。以下 CPU 结果对应文末脚本，历史测量单独标注。按风险列十项，未对源仓做修改。

| 编号与触发 | 失败场景和对照 | 证据与可见结果 | 影响和建议实验 |
|---|---|---|---|
| C01 自由发现、B13 | 引擎输出校验缺口。词表大小 16，首枚替身给 17，随后每槽合法推进一位，包内容改为 16、−1 | CPU，R:609–624,648–659 只判断 EOS、长度和控制字。返回 `[[17,16],[17,-1]]` 且无异常。输入端 `hybridinfer/models/ds41.py:14–18` 有范围校验 | 非法编号能进入成功响应。应先校验各槽有效载荷再提交，回归 0、15、16、−1、末包裁尾及下一请求。未证明真实算子会生成这些值 |
| C02 S09、B14 | 引擎诊断回调可改答案。仅把观察器从只读改成对第 1 槽首个包内 token 赋 7，原值 3 | CPU，R:112–115,619–624,648–655。首枚传列表副本，packet 把后续解析所用对象原样传出。第二槽结果由 `[1,3,3,…]` 变为 `[1,7,7,…]` | 记录器能改变正确输出，且异常控制包也可先被看到。改为校验后传独立副本或仅传脱敏计数，验收对比无回调、原地写及慢回调的结果和时延 |
| C03 自由发现、S05 | 引擎异常路径。B2 上限 8，首包控制字被置零，或记录器抛出 OSError。正常时 7 次排队和读取一一配对 | CPU，R:206–216,625–657。两种异常均已 enqueue 0、1，只 read 0 就退出，未走正常 reducer.check，health() 仍为真。R:639–641 的同步只覆盖特定内存异常 | 对外健康判断无法识别这类中断。以隔离八进程分别注入单秩异常，验证停收、同步排空或整组重建、复测首个合法请求。只证明主机漏读，设备上仍在执行或跨秩挂起均待证 |
| C04 S06、B07 | 引擎快照批次安装非原子。先装两份旧前缀，换成不同内容的两份新前缀，第二份模拟缺文件 | CPU，R:246–301,438–454,583–585，K:161–200。失败后 resident 为空、旧句柄被拒，health 仍真，槽 0 缓存却保留新前缀 (3,3)，完整输入 [3,3,3] 命中 2 | 部分安装已影响后续请求。先完成所有槽及各秩材料核验，失败时保留旧代或明确清空并隔离。用真实可信快照复测末槽缺失、版本不符、跨秩差异及重启 |
| C05 自由发现、A08 | 引擎参数处理。已安装两槽前缀，改一槽内容并指定不存在的 plan，失败后重试原合法句柄。另将 ignore_eos 放入请求字典 | CPU，R:567–605,433–457,534–535。原句柄先命中 [2,2]，拒绝后报 stale。EOS=15 时字典值 True 仍得到两空行，方法关键字 True 则得到各一枚 15 | 迟拒绝破坏已装状态，未知字段静默忽略。字典参数本身未承诺支持。把字段白名单、图存在性校验移到写状态前，比较失败前后句柄、映射、预填次数和输出 |
| C06 B08、B04 | 引擎复用边界。两槽独立命中时仅改变一路首个 token，分别交换失配所在槽 | CPU，R:303–311,446–463,480–481，K:253–266。全中为 [2,2]，两种单槽失配都成 [0,0]，旧批句柄失效。先整体清空再逆序共用槽 0 | 其他会话可能重算长上下文。逐槽保留命中，失配槽单独重算，按两种排列对照有效命中、重算量、页引用和逐枚结果。未证明串答 |
| C07 B05 | 引擎临时页峰值依赖顺序。冷 B2、输出 1024、每轮各进 1，输入 [819200,6144] 与逆序 | CPU 实际 Layout、PagePool、Slot，R:367–378,452–482，K:268–270，L:179–184，P:261–279。长在槽 0 成功，峰值 171 页。长在槽 1 时槽 0 先用 163 页，复制再需 163 页，仅余 135，拒绝。换回原序可成功 | 同一工作集出现可避免拒绝。先模拟逆序预填和复制峰值，再比较内部重排并还原请求顺序、逐槽直接预填。核验 B2/B4/B8、句柄顺序和峰值 |
| C08 B09、A05、B03 | 已记录的容量边界。冷 B2 每路 761856，输出 1024。保持 [1,1] 推进能完成，改为 [6,1] 或 [1,6]，快槽达到上限后仍推进 | CPU，R:586–605,625–645，P:155–159,281–286，`benchmarks/DS41-POOL.md:80–83`。初始 149 页每槽，池余 0。两次分化都在两槽 first 回调后，提交 937 轮、读 936 轮时还需 1 页并报 MemoryError | 最坏位置校验不保证物理页够用。未向外部客户端证实交付。比较保守预留、提前降批与重组慢槽，核对误拒率、失败时间、回收和正确完成数 |
| C09 B02、B03、P09、R01–R03 | 历史性能瓶颈。固定 B8 要等所有槽串行预填后才统一报首枚，早结束的槽继续参与计算。混合长度平均加速也可能伴随最长停顿增加 | R:455–496,594–625；`benchmarks/ds41-scale.jsonl.gz` 第 627 行，512K tuned 中槽 7 从 ready 到 first 间隔 3376.93 ms，整批 118 个已结束槽轮次。第 638–639 行混批最大间隔 36.63→40.99 ms。历史等长回放 B1→B8 总吞吐仅约增 17% 或 25%，见 `benchmarks/DS41-SCALE.md:9–17,33–37` | 单请求预填约束下先测逐槽就绪后立即校验交付，再单独测缩批或补位。保持相同八卡和到达，验证首末延迟、最长停顿、每卡正确完成量，单独定位长序列索引和逐槽 MoE |
| C10 S02、S01、S04、B14 | 产品边界。若直接对外开放，旧引用跨租户复用、撤权、断流或慢客户端均缺少可验证的处理合同 | 静态，`hybridinfer/core/factory.py:7–10` 仅约定 infer、health、close。R:298–301,439–445,567–585,657–659 与 `hybridinfer/models/ds41.py:10–11` 使用内容摘要及槽位校验，未携带租户授权，整批返回无逐请求结束原因 | 上游负责身份、授权引用和撤权，服务与引擎明确取消、背压和终态。用两租户同模板、同业务号重试、慢读及断线验证归属、迟到包与页回收。未核验外部网关，不能断言已越权 |

## 五项必答和历史计量

- **B07 受阻**。暂留可信固定前缀和失配重算。K:136–200 有磁盘保存和恢复，C04 表明恢复失败路径需要先处理。缺回访分布及转出、腾空、回载到可读的计时。获得这些数据后按相同显存预算与实际链路争用比较常驻、重算、卸载回载。
- **B10 受阻**。K:285–289 要求 8 个 HCCL 秩，当前总量只容一组该配置。暂留同池 B1 预填。具备更小可用并行组或等预算分工方案时，再对齐到达、排队、交接字节、失败重试和空闲卡，先验证池内交错能否减少 C09 等待。
- **R01 受阻，已有主机数据**。`benchmarks/ds41-scale.jsonl.gz` 第 627、628 行的 512K B8、32768 输出，按每槽累计 kept 首次达到 32767 的包时刻减 first 再除以 32767，线性分位。stock 均值 7.64470，P50/P90/P99 为 7.64012/7.65561/7.66448，范围 7.64012–7.66546 ms。tuned 均值 6.67705，分位 6.67306/6.68657/6.69431，范围 6.67306–6.69517 ms。最慢均为槽 7。每臂一次整批、8 槽共用包时钟，不能推断生产尾部。混批第 638、639 行均值 5.97947→5.37037 ms，最长间隔包含首枚至首包。
- **R02 受阻，已有净产出数据**。上述 512K 两臂每槽活跃轮合计 43722，整批 5480 轮 × 8，差 118。活跃轮提出 218610，按 kept−1 得接受 218443，计入裁尾前末包，合计裁掉 29 枚。首枚后净产出 262136，平均每活跃轮 5.99552。两臂相同，TPOT 变化来自主机观测周期 45.83392→40.03239 ms，缺模型关键路径时间并集，无法拆出模型与等待。不能将回调包当提交记录。
- **R03 受阻**。上述 512K 批次 `end−begin` 为 255.0073→223.2085 秒，按 262144 个输出除以批时和 8 卡得到 128.50→146.80 token/卡秒，只是固定批引擎速率。无真实到达、拒绝与退出对账、客户质量判据、时延门槛或同精度有效 FLOPs 和硬件峰值，达标吞吐、联合达标率、MFU 未知。需补独立客户端和全分配窗口记录。

## 可重放证据

在该 HybridInfer 快照根目录将下列代码交给带 NumPy 的 Python 以 `python -B -` 从标准输入运行。仅抽取快照中指定定义，去掉页预算函数的一行相对导入并使用同一定义的 BASE。保留主机准入、页池、状态转换、包解析和提交逻辑。内存映射使用仓库测试替身，张量、磁盘加载、模型、同步和设备图均为模拟，未执行 NPU。短输出仅用于故障分支。CPU 中的 1024 用于验证容量，不作速度对照。

```python
from pathlib import Path
from types import SimpleNamespace as NS
from dataclasses import dataclass,field
import numpy as np
d=Path('hybridinfer/backends/ascend950')
def src(f,i,j):return '\n'.join(f.read_text(encoding='utf8').splitlines()[i-1:j])+'\n'
exec(src(Path('hybridinfer/models/ds41.py'),1,18))
torch=NS(inference_mode=lambda:lambda f:f,npu=NS(synchronize=lambda:None))
exec('from __future__ import annotations\n'+src(d/'ds41.py',19,34)+src(d/'ds41.py',89,282))
exec(src(d/'ds41_runtime.py',18,116)+src(d/'ds41_runtime.py',149,659))
exec(src(d/'ds41_slots.py',157,202))
exec(src(d/'ds41_pages.py',7,375).replace('from .ds41 import BASE',''))
exec(src(Path('tests/test_ds41_pages.py'),12,49))
class T:
 def __init__(self,n=0): self.n=n
 def item(self): return self.n
 def clone(self): return T(self.n)
 def data_ptr(self):return id(self)
 def copy_(self,v): self.n=v.n
Memory.tensor=lambda *x:T()
def _ring_state(e):return {}
def _restore_rings(e,s,pos):e.model.position=e.model.hash.position=e.draft.position=pos
def prefill(e,ids,pos):
 assert e.model.position==pos
 _restore_rings(e,{},pos+len(ids))
 return T(e.answer)
def load(c,directory,ids,**kw):
 if directory=='bad':raise FileNotFoundError('test')
 _restore_rings(c.engine,{},BASE+len(ids))
 c.pin(ids,T(1))
PrefixKV.load=load
def worker(paged=False,keeps=(1,1),values=(2,3)):
 w=DeepSeekBatch.__new__(DeepSeekBatch)
 w._check=lambda:None
 w.batch_mode='tp8'
 w.fusion='none'
 w._clear_prefixes()
 cap=1<<20
 w.starts=[]; w.calls=[]; w.reads=[]
 h=object(); r=NS(check=lambda:None)
 def lane():
  e=NS(model=NS(layers=[],head=h,hash=NS(history=T()),shared={}),draft=NS(stages=[]),
       journal=NS(cap=cap,bank=T(),rings=T()),reducer=r,cfg=NS(vocab_size=16),answer=1,
       _seed_graph_state=lambda *args:None,eos_id=15,stop_pos=cap-8)
  e._restore_base_1024=lambda:_restore_rings(e,{},BASE)
  return e
 w.lanes=[lane(),lane()];w.engine=w.lanes[0]
 if paged:
  fs=[]; off=0
  for k in (2,2,2,1):
   for u in (1024,256):
    fs.append(Field(off,u,k));off=fs[-1].end(cap)
  p=PagePool(Layout(cap,off,16<<20,tuple(fs)),Memory())
  p.preallocate(8,.95)
  for e in w.lanes:e.journal.paged=p.new(BASE)
  w.pool=p
 w.cache=PrefixKV(w.engine,'test')
 def read(i):
  w.reads.append(i)
  a=np.zeros((len(w.starts),10),dtype='<i8')
  for j,(pos,*_) in enumerate(w.starts):
   k=keeps[j]
   a[j].view('<i4')[:3]=[pos+(i+1)*k,k,k-1]
   a[j,4:]=values[j]
  return a
 w.graphs={(b,'tp8'):NS(enqueue=w.calls.append,read=read) for b in (1,2)}
 return w
def request(a=2,b=2,n=2,**kw):return dict(token_ids=[[1]*a,[2]*b],max_new_tokens=n,**kw)
def trial(w,q,obs=None):
 try:
  x=w.infer(q,observer=obs)
  print('ok',x['cache_hits'],[len(y) for y in x['token_ids']], [y[:3] for y in x['token_ids']])
 except Exception as ex:print(type(ex).__name__,str(ex)[:100])
old=[('ok',[1,1]),('ok',[2,2])]
for j in (0,1):
 for plan in ('auto','typo'):
  w=worker(); handles=w.load_prefixes(old)
  q=dict(prefix_ids=handles,suffix_ids=[[1],[1]],max_new_tokens=1)
  trial(w,q)
  nxt=request(3,3,1,plan=plan);nxt["token_ids"][j][0]=4
  trial(w,nxt)
  trial(w,q)
for k in [(1,1),(6,1),(1,6)]:
 w=worker(True,k)
 seen=[]
 def record(t,j,x):
  if t=='first':seen.append(j)
 trial(w,request(761856,761856,1024),record)
 print('keeps',k,len(w.reads),len(w.calls),seen,w.pool.high_water,len(w.pool.free))
for j in (0,1):
 w=worker(True)
 handles=w.load_prefixes(old)
 q=dict(prefix_ids=handles,suffix_ids=[[1],[1]],max_new_tokens=1)
 nxt=request(3,3,1,plan='typo');nxt["token_ids"][j][0]=4
 trial(w,nxt)
 trial(w,q)
w=worker(True)
for req in (request(6144,819200,1024),request(819200,6144,1024)):
 trial(w,req)
 print(w.pool.high_water,len(w.pool.free))
old=[('ok',[1,1]),('ok',[2,2])]
for change in (None,0,1):
 w=worker(True)
 handles=w.load_prefixes(old)
 q=dict(prefix_ids=handles,suffix_ids=[[1],[1]],max_new_tokens=1)
 trial(w,q)
 nxt=request(3,3,1)
 if change is not None:nxt["token_ids"][change][0]=4
 trial(w,nxt)
 trial(w,q)
w=worker(True);handles=w.load_prefixes(old)
try:w.load_prefixes([('ok',[3,3]),('bad',[4,4])])
except Exception as e: print(type(e).__name__,w.cache.tokens,w.resident,w.health())
trial(w,q);trial(w,dict(token_ids=[[3,3,3]],max_new_tokens=1))
w=worker(True);w.engine.answer=15;trial(w,request(n=1,ignore_eos=True))
print('method kw',w.infer(request(n=1),ignore_eos=True))
for v in ('pass','edit','throw','control'):
 w=worker(True)
 def obs(t,j,x):
  if t!='packet': return
  if v=='edit':x[1,4]=7
  if v=='throw':raise OSError('logger failed')
  if v=='control':x[0,0]=0
 trial(w,request(n=8),obs)
 print(v,w.health(),w.calls,w.reads)
w=worker(True,values=(16,-1));w.engine.answer=17;trial(w,request())
import numpy as np,gzip,json
with gzip.open('benchmarks/ds41-scale.jsonl.gz','rt') as records:
 for lineno,s in enumerate(records,1):
  x=json.loads(s)
  if x.get('event')!='scale_request' or x.get('phase')!='measure' or x.get('limit')!=32768 or x['batch']!=8:continue
  kk=np.array(x['kept'])
  r=np.argmax(np.cumsum(kk,axis=1)>=32767,axis=1)+1
  t=np.array(x['stamps'])[r-1]-x['first']
  a=t/32767
  print(lineno,x['case'],x['arm'],r,len(x['stamps'])*8-sum(r),a.mean(),np.quantile(a,[0,.5,.9,.99,1]),np.argmax(a),t.sum()/r.sum(),32767*8/r.sum(),(x['end']-x['begin'])/1000,x['throughput']/8,max(np.diff(x['stamps'])),(np.array(x['first'])-x['begin']).mean(),x['bad_ranks'])
  print('raw kept',kk.sum(), 'raw accepts',kk.sum()-kk.size, 'proposals',kk.size*5,'cut',sum(sum(ks[:m])-32767 for ks,m in zip(kk,r)), 'slot7 ready to first',x['first'][7]-x['prefill'][2][-1])
import gzip,json,numpy as np
with gzip.open('benchmarks/ds41-scale.jsonl.gz','rt') as g:
 for k,s in enumerate(g,1):
  if k in [627,628,638,639]:
   x=json.loads(s)
   ts=np.array(x['stamps'])
   c=np.array(x['kept'])
   rounds=np.argmax(np.cumsum(c,axis=1)>=32767,axis=1)+1
   print(k,x['prefill'][:3],x['first'][7],max(np.diff(np.r_[min(x['first']),ts])),np.argmax(np.diff(np.r_[min(x['first']),ts])),sum(sum(y[:m])-m for y,m in zip(c,rounds)),sum(rounds)*5, max(ts[-1]-ts[rounds-1]))
```

## 限制和题面反馈

历史归档为 2026-12-24 的重复序列、每槽未命中 128 个 token，比较 flow_wire/V19 与历史基线，详见 `benchmarks/DS41-SCALE.md:5–17`。记录对应重构前版本 9fa6e3a，当前快照未在设备复测，未确认权重、分词、精度、TPOT41 构建和运行时与生产一致。`hybridinfer/ds41_scale.py:22–29,80–116` 说明计时语义，原始记录字段和当前脚本有版本差异。测试无网络、设备或生产网关，不做外部研究。独立实验仅登记本表，完整题账由主审维护。

B05、B08、B09 分别引导了槽位置换、唯一失配和接受速度分化，S06 促成半安装后两种重试，S09 促成观察器写入测试。B13、S05、A08 与自由发现交叉验证，R01–R03 有助区分主机观测、净产出与外部交付。盲点在于题面没有直接要求把临时复制峰值、逻辑位置和物理扩页写成同一笔逐步页账，亦未直接要求区分请求字典与方法关键字的同名参数。建议把两项作为 B05/B09 和 A08 的具体复现提示。
