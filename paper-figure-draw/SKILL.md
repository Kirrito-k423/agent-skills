---
name: paper-figure-draw
description: 面向计算机体系结构、AI 系统与软硬件协同顶会论文（ISCA/MICRO/HPCA/ASPLOS/SOSP/OSDI/MLSys）的矢量论文画图 Skill。借鉴 PaperDraw 的参考图池、主对话编排、跨模型多画手并行对抗、拼版选优与独立盲审校对机制，并内置 7 张 SAFARI/体系结构顶会风格参考图池与视觉令牌，统一覆盖机制流程图、结构对比与字段布局图、以及多负载分组/分布/堆叠实验数据图。用户要求绘制论文首图、架构流程图、页表/张量/缓存结构布局图、顶会实验柱状图或堆叠分解图、参考 PaperDraw 组织多模型对抗作图、对论文图表做印刷级矢量 PDF 体检与盲审校对时使用。不用于撰写或润色论文正文（改用 sxfxrx-paper-polisher）、制作商业汇报 PPT（改用 huawei-html-ppt）或制作交互式网页动画（改用 principle-animation-explainer）。
---

# 顶会论文画图器

面向体系结构与系统论文的一体化画图工作流：**一套统一视觉规范、三种图形语法、两条渲染路径、一项印刷硬门禁**。吸收 `PaperDraw` 的参考图定标、多画手对抗、拼版选优与独立盲审机制，并针对体系结构/系统论文（ETH SAFARI Utopia/Victima 等顶会风格）重构色板、版式、统计口径与自动化体检脚本。

## 不可违背的底线

1. **事实与数据零编造**：所有机制路径、字段名、数值、基线与实验条件必须来自论文正文、源码或原始数据文件。区分「端到端实测」「微基准校准仿真」与「解析估算」，缺失字段或位宽时只画逻辑映射，严禁伪造 bit 偏移、ABI、延迟分布或把 OOM 静默填为 `0`。
2. **印刷物理尺寸为准**：统一使用 PDF `bp`（1 inch = 72 bp），TeX 槽宽通过 $W_{\mathrm{bp}} = W_{\mathrm{TeX\,pt}} \times \frac{72}{72.27}$ 换算。单栏典型槽宽约 `234–245 bp`，双栏跨栏约 `486–506 bp`。禁止画大再盲目缩放导致印刷字号崩溃。
3. **单一真相视觉令牌**：SVG 与 Matplotlib 均读取 [assets/tokens.json](assets/tokens.json)。按语义对象分配颜色（橙=新机制/核心写入、绿=命中/收益、蓝=常规存储/主分量、灰褐=基准静态结构、黄=决策估计器、红=警告/基线参考），跨图保持同对象同色。
4. **两条渲染路径分离**：
   - **机制/流程/布局图**：采用精确坐标的内联 SVG HTML，通过 `scripts/printpage.py` 经 Chrome Headless 导出单页矢量 PDF 与 3× PNG。
   - **实验数据图**：采用 Matplotlib 原生 PDF 后端（`scripts/safari_plotkit.py`，`pdf.fonttype=42`），固定 `figsize` 槽宽，不经浏览器二次转印。
5. **三维度独立验收**：**数据真实性**（`validate_data.py` + 事实盲审）、**印刷正确性**（`figcheck.py` 0 ERROR + 同物理尺寸拼版）、**视觉质量**（参考图对照 + 作者目视判断）分别验收，任一失败不得宣称完成；模型调用失败必须如实标记 `failed`，严禁伪装成无错通过。
6. **外行可读、零代码代号泄露**：坐标轴、图例与标注框严禁直接照搬实验脚本或 CSV 内部代号（如 `M16:1`、`DS1/5`、`DSA32`、`eta_slope`）或自造缩写黑话，须转译为清晰直白的机制短语；竖排柱图横轴放不下完整中文标签时，主动改用横向柱状图。涉及反直觉数量/倍率跃迁的机制图须用等比块宽与分项标注补齐算术桥；与核心结论无关的边缘诊断点应直接移除，不靠叠免责标注塞进画布。

## 选择图形语法与参考图

绘制前先在 [assets/reference-pool/index.json](assets/reference-pool/index.json) 检索对应参考图并阅读对应语法规范；多图论文先统一规划全篇图表清单（每图只承载一个核心结论、同对象同色、图类不重复）。

| 图形语法 | 适用场景 | 核心参考图 | 必读规范 | 渲染路径 |
|---|---|---|---|---|
| `mechanism` | 系统架构、数据/控制流、状态机、异步流水与依赖链路 | `ref01`、`ref02`、`ref03` | [references/mechanism.md](references/mechanism.md) | HTML/SVG → Chrome 矢量 PDF |
| `layout` | Baseline vs Ours 对比、目录映射、内存层级与字段/位级布局 | `ref04`、`ref05` | [references/layout.md](references/layout.md) | HTML/SVG → Chrome 矢量 PDF |
| `experiment` | 多负载加速比分组柱、裕量/延迟分布、归一化步时/流量堆叠分解 | `ref06`、`ref07` | [references/experiments.md](references/experiments.md) | Matplotlib (`safari_plotkit.py`) → PDF |

> **参考图使用纪律**：参考图池中的 PNG 多包含上下拼接子图、原论文题注与截图分隔线。画手只学习子图内部的排版密度、线宽层次、黑圈编号、对齐方式与坐标细节，**严禁模仿截图拼接蓝线、投影阴影或把 `\caption` 写进矢量画布内部**。用户可通过替换或新增 PNG 并更新 `index.json` 扩展参考图池。

## 标准执行流程

1. **建立工作室与冻结边界**：为单张图建工作目录，沉淀输入数据快照、证据等级说明、槽宽（TeX pt 或 PDF bp）、核心结论句与目标参考图。数据图先跑 `scripts/validate_data.py` 锁定原始指标、分母与 OOM 占位。
2. **单画手或跨模型多画手绘制**：
   - 常规需求直接按对应语法规范绘制；关键首图、复杂架构图或用户明确要求对抗/择优时，阅读 [references/variants.md](references/variants.md)，在**冻结同一事实、槽宽与基线**的前提下，派发跨模型家族（如 Gemini 与 Codex/Astra）独立并行绘制**信息组织方式明显不同**的候选稿（严禁仅靠换色制造伪变体）。
   - 每份候选必须同时输出：可编辑源码（`.html` 或 `.py`）、对象清单 sidecar（`.manifest.json`，标明文本、黑圈编号与纹理区）、单页矢量 `.pdf`、3× 审视 `.png` 以及独立题注 `.caption.txt`。
3. **印刷硬门禁体检**：每次出图后立刻运行 `scripts/figcheck.py`，拦截空白页、整页位图、宽度超差、多页溢出、页边截字、真实文本碰撞、Type 3/未嵌入字体、过小印刷字号与过细线条。
4. **双模式拼版与选稿**：运行 `scripts/sheet.py` 同时生成「等宽外观初选图（`grid`）」与「同 DPI 原物理尺寸对照图（`truescale`）」，必要时切出细部放大图（`crop`），交由用户按眼选定方向并保留原意修改，不替用户越权拍板审美偏好。
5. **独立盲审校对与精修**：选定方向后，阅读 [references/proof.md](references/proof.md)，由未参与绘制的独立模型（推荐异构模型）分别执行**事实核查**与**印刷版面审视**，状态显式记为 `pass / issues / failed / skipped` 并绑定 PDF 的 SHA-256。修复全部实锤问题并复跑 `figcheck.py` 通过后交付定稿。

## 常用脚本命令

本 Skill 所有 Python 脚本内嵌依赖声明，推荐使用 `uv run --no-project` 在隔离环境中执行（`common.py` 与 `validate_data.py` 仅需 Python 3.10+ 标准库）：

```bash
# 1. 渲染 HTML/SVG 或 Matplotlib 脚本为矢量 PDF 与 3x PNG（独立临时目录 + 原子替换）
uv run --no-project --with pymupdf --with fonttools --with pillow --with matplotlib --with numpy \
  scripts/printpage.py figure.html --out out/figure.pdf --scale 3

# 2. 印刷级 PDF 硬门禁体检（支持 --tex-pt 自动换算 bp 与 --manifest 精确白名单）
uv run --no-project --with pymupdf --with pillow \
  scripts/figcheck.py out/figure.pdf --tex-pt 506 --manifest out/figure.manifest.json

# 3. 候选多稿拼版：外观初选（grid）与同物理尺寸真印刷比例对照（truescale）
uv run --no-project --with pymupdf --with pillow \
  scripts/sheet.py grid compare_fit.png A=a.png B=b.png --per-row 2 --width 1500
uv run --no-project --with pymupdf --with pillow \
  scripts/sheet.py truescale compare_true.png A=a.pdf B=b.pdf --dpi 220

# 4. 实验数据一致性与 S×r=1 / GMEAN / OOM 占位校验
python3 scripts/validate_data.py data_spec.json
```

## 交付清单

每张最终交付的论文图必须附带：
- 可复现源码（`.html` 或 `.py`）及数据/令牌输入清单；
- 单页矢量 `.pdf`（嵌入字体）与对应 3× `.png`；
- `figcheck.py` 零 ERROR 检查输出与独立盲审状态记录（附成图 SHA-256）；
- 精炼、肯定陈述、无防御性免责语的图注文本（区分实测/模拟/估算来源）。
