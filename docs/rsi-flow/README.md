# RSI 全流程 · 方案评审、引擎执行与实测反馈

[下载单文件交互图](https://github.com/HiC4Sh1e/HybridAgent/raw/refs/heads/main/docs/rsi-flow/out/RSI.html) · [在线阅读模块输入输出与源码](MODULES.md) · [下载完整资料包](https://github.com/HiC4Sh1e/HybridAgent/raw/refs/heads/main/packages/RSI-Flow.zip)

从 **1.1 制定实验计划** 开始。常规引擎优化按计划进入 1.4，评测专家引导效果时先经过 1.2 和 1.3。下载 HTML 后用浏览器打开，选择「完整流程」「引擎优化」或「评测迭代」，点击任一节点查看输入、处理、输出、适用条件与代码链接。交互页面可以离线使用，访问外部源码需要网络。

![RSI 全流程图，展示 15 个节点、18 条数据流和两条反馈路径](out/RSI.png)

## 三个核心仓库

| 仓库与图示版本 | 输入 | 输出 |
|---|---|---|
| [HybridAgent · da4a2a0](https://github.com/HiC4Sh1e/HybridAgent/tree/da4a2a0c5394c5fb86e1ee954e9a3fa62c618dc7) | 公开任务、专家技能与题库、匿名提案、实测证据 | 逐案许可、盲评记录、引导效果和待验证的新版本 |
| [HybridRSI · fb3ded4](https://github.com/HiC4Sh1e/HybridRSI/tree/fb3ded4af4c242996aa2f358f7235b7725636534) | 工作负载、引擎源码、可信计划与历史数据 | 工作区、对照实验、校准记录和基线建议 |
| [HybridInfer · 7cafb6e](https://github.com/HiC4Sh1e/HybridInfer/tree/7cafb6ed03dd2c3977fc990627ec180d08f0ece5) | 模型、后端、硬件、输入 token 和执行配置 | 可运行的执行器、生成结果、缓存命中和时序数据 |

截至 2026 年 12 月 31 日，四个知识上游供只读检索。后端依赖按模型、硬件和模式选择，AgentX 为可选轨迹来源。详见[各环节的输入输出与源码](MODULES.md)。

- **引擎反馈**将可比的实测、失败反例和校准参数带回下一轮计划。仿真用于筛选，正式实测决定推荐。
- **评测反馈**将预测与实测的偏差送回专家方法、条件追问或评审准则。两位设计者和一位评审员分别工作，主持者另行组织。评审许可、设备授权和正式合入分别处理。

## 查看与编辑

[PNG 图片](out/RSI.png) 用于报告和演示，[SVG 矢量图](out/RSI.svg) 保留文字，[draw.io 源文件](out/RSI.drawio) 可在 diagrams.net 编辑节点和连接。[HTML 文件](out/RSI.html) 集成了全部模块说明。图形风格参考 EdrawMax 的信息数据流程图模板。

## 在本地重建

成品无需安装依赖。重建时进入本目录，在装有 Python 3.10、Pillow、微软雅黑和 Chrome 的 Windows 环境运行以下命令。源码引用已固定到图示版本，无需克隆其他仓库。

```powershell
py -3.10 -B web.py
py -3.10 -B render.py
py -3.10 -B qa.py
```

- `web.py` 读取 `make.py`、`catalog.py` 和 `viewer.html`，生成 SVG、draw.io、交互页和 MODULES.md。
- `render.py` 通过无界面浏览器把 SVG 导出为 PNG。可用 `RSI_CHROME` 指定浏览器路径，用 `RSI_FONT` 和 `RSI_FONT_BOLD` 指定排版检查所用的字体文件。浏览器也需具备相应字体。
- `qa.py` 检查 XML、连接端点、桌面和窄屏交互、文字重叠及源码入口数量。draw.io 客户端中的手动编辑和回存未单独验证。
