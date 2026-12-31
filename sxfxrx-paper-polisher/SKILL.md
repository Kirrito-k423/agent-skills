---
name: sxfxrx-paper-polisher
description: 按 ETH Zürich SAFARI 组（Onur Mutlu）《Writing Resources/good paper》写作规范与 MICRO 2023 论文 Victima（arXiv:2310.04158，DOI 10.1145/3613424.3614276）范例，不仅用于论文润色，更作为长期 AI 研发与研究迭代循环的核心锚点与活文档产物（以展示好材料为核心，贯穿起草、显性留白、与用户及其他 AI 协同交互、实验/调研回填补充、全周期实验演进表与相对基线 1.0x 性能增益图、语义化版本 PDF 修订日志、到终稿润色定稿全周期）。默认启用至少两家不同厂商顶级 AI（如 Google 与 OpenAI）跨模型对抗，强制联动 $paper-figure-draw 绘制与体检印刷级矢量插图，并默认交付可直接提交 arXiv 或顶会（ISCA/MICRO/HPCA/ASPLOS/SOSP/OSDI/MLSys）采纳的 LaTeX 双栏源码与编译 PDF（支持中英文、规范人类作者/单位/邮箱与协作 AI 署名，含多级 PDF 书签大纲）。适用于起草带留白与双演进账本的迭代研究锚点 PDF、按 SAFARI 规范重构或润色论文、联动 chinese-wording-polish 清除中文 AI 浓缩腔及编译可投稿双栏 LaTeX PDF；不用于技术博客去调试流水账（改用 article-readability-check）、操作规范简化英语（改用 asd-ste100）或管理层汇报日报（改用 ascend-infra-report-polisher）。
---

# SAFARI 风格论文研发锚点与润色器

把论文视作“算法与艺术的结合体（an algorithm and an art at the same time）”，同时更把它作为 **AI 研发与研究迭代循环的核心锚点与交互产物**：核心思想是**用可直接拿出手的好材料（arXiv / 顶会级双栏 LaTeX PDF）驱动整个思考、实验与协作过程**。在 AI 迭代周期中，持续通过对这份双栏 PDF 的**起草 → 显性留白（待补实验/待调研缺口）→ 与用户及其他 AI 交互评审 → 增量回填补充 → 终稿润色定稿**，让用户与多家顶级 AI 始终围绕同一份高密度、可复算、无黑盒的活文档高效推进。

本 Skill 将 ETH Zürich SAFARI Research Group 的《Writing Resources/good paper》转化为可执行的五层工作流，以 MICRO 2023 论文 *Victima*（`arXiv:2310.04158`，`acmart` `sigconf` 双栏样式）作为结构、排版与逐字挑刺基准。

## 选择工作模式

根据当前研发阶段与用户请求自动选定模式，默认无需反复询问：

| 模式 | 触发场景 | 交付内容 |
|---|---|---|
| **研发锚点迭代模式（全周期核心）** | 项目仍在推进中，需要以双栏 LaTeX PDF 作为长期研发锚点起草、记录留白、与用户/其他 AI 交互并随新实验或调研逐轮完善 | 产出/更新可编译双栏 LaTeX 源码与 PDF；明确区分已证实内容与**显性留白标记**；文末同步维护**全周期实验演进表（含类型/时间/耗时/结果）**、**相对基线 `1.0×` 性能演进图**与**语义化版本 PDF 修订日志表**，并附“下轮待消解留白清单”与多厂商 AI 评审焦点 |
| **润色定稿模式** | 事实与实验基本齐备，用户要求润色、改写、排版或发布可直接投稿的双栏 PDF | 经多厂商 AI 对抗审校、`$paper-figure-draw` 图件体检与终检门禁后，直接交付零留白的双栏 LaTeX 源码、编译 PDF、改动摘要与待补项 |
| **诊断体检模式** | 用户要求审稿、检查、挑刺、评估当前写法，或要求先看问题再改 | 不改原文；优先由异构顶级 AI 按“阻断录用 → 显著影响 → 逐字细节”输出问题定位、违反规则与局部替换句 |
| **结构重构模式** | 用户提供零散草稿、实验结果或大纲，要求按 SAFARI 结构重写某章或全文骨架 | 先提炼“问题 → 重要性 → 目标 → 核心思想 → 机制 → 关键结果”六要素主线，再落盘为双栏 LaTeX/Markdown 骨架并显性标注 `[待补：...]` 留白 |

## 不可违背的底线

1. **绝不编造事实，用显性留白驱动迭代**：不捏造实验数据、基线对比、硬件开销、观测因果或参考文献。研发中途缺失的实测、调研或基线一律用结构化留白标记显性呈现（Markdown 中用 `[待补实验：...]` / `[待调研：...]`，LaTeX 中统一使用双参数宏 `\openGap{类型}{具体事项}`），作为下一轮与用户及协作 AI 交互的任务锚点；终稿切换为 `\draftgapsfalse` 时，任何残留 `\openGap` 均触发编译报错以强制清零，或由作者明确划入“局限与未来工作”。
2. **arXiv / 顶会可采纳双栏 LaTeX PDF 为默认产物**：默认交付可直接提交 arXiv 或顶会（如 MICRO/ISCA/HPCA/ASPLOS/SOSP/MLSys）采纳的 **LaTeX 双栏源码（`.tex` + 参考文献 + 矢量图 `.pdf`）与编译 PDF**，版式默认参照 *Victima*（`arXiv:2310.04158`，`acmart` `sigconf` 双栏样式），支持英文原生与中文 `xeCJK` 可移植字体排版。署名严格区分三种交付形态：**研发协作版**（或用户显式要求 AI 联名时）展示人类作者与协作 AI 及对应公司分工；**正式 arXiv 投稿版**遵循 arXiv 作者政策，仅列人类作者，将 AI 模型与公司写入首页披露脚注或致谢；**顶会投稿版**严格遵照当届 CFP 匿名与 AI 披露要求。禁止默认退回单栏网页/HTML 博客风导出；仅在用户明确要求单栏内部长文时切换单栏。
3. **画图强制联动 `$paper-figure-draw`**：凡新建、重绘、修改或体检论文插图（架构流程图、结构布局对比图、多负载实验数据图），**必须调用 `$paper-figure-draw` Skill**，先从当前模板实测 `\textwidth` / `\columnwidth`（`acmart` `sigconf` 典型参考为跨栏 `504 bp` / 单栏 `240 bp`）并按 `--tex-pt` 换算生成嵌入字体的单页矢量 `.pdf` 直插 LaTeX `\includegraphics`，过 `figcheck.py` 0 ERROR 与独立盲审校对，且图注与正文逐字同步。
4. **默认多厂商顶级 AI 跨模型对抗（至少两家）**：论文起草/重构红队、核心图件选优、Check 2 零背景盲审与成稿 PDF 终检，默认必须调用**至少两家不同厂商的顶级 AI 模型**（例如 **Google** 与 **OpenAI** 旗舰，可按需加入第三家如 Anthropic / MiniMax / DeepSeek）独立对抗。**任何同厂商模型组合一律按单厂商计算**，严禁冒充跨厂商对抗；若当前环境确实仅有一家厂商可用，仅允许以 `single-vendor-fallback` 交付迭代稿并显式披露原因，不得宣称通过跨厂商终审签收。
5. **保留原稿语种与格式，实质改进优先**：英文论文保持英文，中文论文保持中文；审校与协作说明默认用中文。修改 `.tex`/`.md` 完整保留 `\cite{}`、`\ref{}`、`\label{}` 与公式。先修主线、结构、逻辑与留白闭环，再修句式与逐字细节。
6. **控制防御性噪音与防审稿补丁膨胀（Audit-Patch Hygiene）**：把必要前提与实验条件直接说准，不堆砌反复道歉或免责尾句；面对评审或异构 AI 质疑的边缘数据点，先判断是否支撑核心结论，若无关直接删除该支线，严禁靠叠多层防御性括号强行保留。
7. **长期研发锚点双账本与相对基线/理论上限增益图（研发锚点模式必选）**：在长期迭代任务的论文附录中，通过编译开关 `\ifanchorledger` 强制维护两份结构化账本与一张演进图（完整模板与规范见 [长期研发锚点双账本与性能演进规范](references/living-anchor-ledger.md)）：
   - **全周期实验演进总账表**：逐项记录每个实验里程碑的编号、七类标准化类型（`I` 调研/基建、`V` 验证/定标、`A` 算法优化、`E` 工程优化、`DFX` 可靠性/容错/有界兜底设计、`Ab` 消融实验、`Tr` 探索尝试/负结果）、真实执行时间、耗时、设计思路与实测效果；严禁编造时间或隐瞒失败/证伪尝试；
   - **相对基线 `1.0×` 与理论性能上限演进图**：联动 `$paper-figure-draw` 绘制矢量轨迹图，在严格同负载面板下以核心基线为 `1.00×`，同时标出可复算的**物理理论上限**（如峰值 TFLOPS、硬件带宽上限或零 I/O 算力下界）与**当前距上限差距**；为每个节点标注**实验类型专属符号**（明确区分性能提升、DFX 兜底、消融拆解与负结果回退）及单步边际跃迁，让读者一眼看清哪一步提升最多、距离上限还有多远；
   - **PDF 语义化版本演进日志表**：采用 `vMAJOR.MINOR.PATCH` 版本号与顺序行号 `#`，精炼记录每轮对话的触发时间、用户修改方向与 AI 改动摘要，并加粗标明触发大版本号变更的关键里程碑。

## 研发循环工作法（以双栏 PDF 为核心锚点）

当本 Skill 承担 AI 研发循环的核心锚点时，按以下五步螺旋推进，每轮迭代都产出可直观阅读和批注的新版双栏 PDF：

1. **立骨架、出首版双栏 PDF（起草）**：先对齐六要素主线，立刻搭出 `acmart` 双栏 LaTeX 骨架并编译首版 PDF（`v0.1.0`），同步初始化附录实验演进表与 PDF 版本日志表，把“我们要证明什么、怎么设计、缺什么证据”一次摊开在桌面。
2. **显性留白（划定待办边界）**：对尚未跑通的实验、未验证的假设、待补充的调研文献与待绘制的图表，在对应章节和图位插入醒目的结构化留白（如 `[待补实验：...]`、`[待调研：...]`、`[待绘：图 X，槽宽 504 bp]`），形成研发路线图。
3. **以 PDF 为界面开展多方交互**：将当前 PDF 交用户把关方向，同时按 [多厂商顶级 AI 对抗协议](references/multi-vendor-adversarial.md) 派发另一家厂商顶级 AI（如 OpenAI 与 Google 互审）直击逻辑漏洞、指出缺失对照或提出更优实验方案。
4. **实验/调研回填、账本追加与图件刷新**：每完成一轮实验、仿真、调研或 PDF 改版，立即把真实数据回填正文与三线表，调用 `$paper-figure-draw` 替换图位并**同步更新附录实验演进表、相对基线 `1.0×` 性能演进图，以及按语义化版本号在 PDF 修订日志表追加新行**，划掉对应留白标记后编译新版双栏 PDF。
5. **消解全部留白并终检定稿**：当所有留白闭合（或合理沉淀为“局限/未来工作”），依次通过五层润色与三道终检关卡，切换关闭草稿留白提示（正式双盲投稿可按 CFP 选切 `\anchorledgerfalse`），输出可投稿的干净双栏 LaTeX 工程与 PDF。

## 五层润色流程

按以下五层顺序推进；用户只提供单段或单章时，自动裁剪到对应层级：

### 第一层：宏观主线与读者校准

先以“**极忙、聪明、没有本领域背景、只想快速抓重点**”的读者视角通读原稿，提炼并核对六要素是否从开篇起一路贯通：

1. **解决什么问题**（开篇第一句即清楚）
2. **为什么重要**（紧随其后，有定量或直觉支撑）
3. **本文目标**（明确、可检验，且在 Motivation 末尾重申）
4. **核心思想（Key Idea）**（一句话能复述的根本切入点）
5. **高层机制（Mechanisms）**（核心组件、各自目标及协作方式）
6. **关键实验结果（Key Results）**（带明确对比基线、数量级与开销代价）

若摘要与引言在读完前仍未能说服读者，优先重构摘要与引言，不急于打磨后文枝节。

### 第二层：章节算法重构

逐章对照 SAFARI 章节结构检查缺漏与顺序。执行细粒度改写前，阅读 [章节写作模板](references/section-templates.md)；需要对照顶会实战范例时，阅读 [Victima 论文范例拆解](references/victima-exemplar.md)。

| 章节 | 必备推进顺序与硬性检查点 |
|---|---|
| **Title（标题）** | 准确点出核心收益与关键机制；多行折行必须按逻辑语义边界断开（Tip 7），不切断固定词组 |
| **Abstract（摘要）** | 问题 → 重要性 → 现有方案短板 → 本文目标与核心思想 → 高层机制（清晰展开）→ 关键量化结果；**严禁塞入括号次要补丁、边缘例外数字与自造缩写黑话** |
| **Introduction（引言）** | 与摘要同序但充分展开：补背景与动机图/前向引用 → 明确目标 → 细化核心思想与机制 → 细化对比基线与结果 → 条目化 Contributions |
| **Background（背景）** | 让领域外读者完全看懂后续设计；配合编号流程示意图手把手讲解基础机制；反直觉倍率/数量跃迁须给最小算术桥 |
| **Motivation（动机）** | 用定量数据和论证同时激励“问题之痛”与“本文路线之机”；**小节末尾必须显性重申目标（Reiterate Goal）** |
| **Key Observations / Insights（关键观察与洞察）** | 先给总体概览；每条观察紧跟对应洞察。**对建模/分析/选型类论文，须将“客观规律与趋势（Insights）”与“可执行工程决策（Conclusions）”显式拆层，严禁混写** |
| **Actionable Conclusions（多维工程决策结论，选型/分析类论文）** | 按**“总体结论 + 2–4 条关键边界条件 + 附录对照表”**分层收束：先用 1 句话定出经多维精细建模验证后依然稳健的总体路线，再用 2–4 条独立短句列出改变硬件/策略档位的边界条件，将完整多维对照矩阵收入附录；严禁笛卡尔积式 `if-else` 铺陈或把新维度塞进旧括号，**更严禁把“采用三层结构”“主航道”“换档开关”“细表沉附录”等写作方法论话术和自造比喻写进论文标题、正文或图内** |
| **Mechanism / Modeling Design（机制与建模设计）** | 先高层概览与路线图，再平行展开各组件/简化方程；**标题与正文禁用问号**；**严守单向后向引用（不剧透后文实验、洞察或采购结论）**；正文严控 5–8 核心符号，完整定理证明沉入附录，核心权衡方程配纯符号机理图 |
| **Implementation（实现）** | 同样先给高层概览，再展开位宽、元数据布局、伪代码或系统集成细节 |
| **Methodology（方法）** | 简明但完备：平台/模拟器、负载清单、对比基线定义、关键参数表清楚无歧义 |
| **Results（实验结果）** | 严格套用**五步法**：① 实验目标 → ② 实验设置 → ③ 仔细解释图表（指标、横纵轴、基线）→ ④ 按重要性降序给出 N 条带因果解释的观察 → ⑤ 末句给出总结论（`We conclude that ...`） |
| **Related Work（相关工作）** | 固定三步开篇（首创声明 → 已定量对比范围 → 分类路线图）→ 分主题小节**按方法类别成组对比（compare in bulk）**，避免逐篇点名流水账 |
| **Conclusion（结论）** | 重申本文工作，聚焦核心贡献、关键结果与主要结论；不引入全新未论证主张 |

### 第三层：图表与排版自解释审查（Tip 1，强制联动 `$paper-figure-draw`）

**硬性画图联动**：凡需要新建、重绘、修改或体检论文插图，**必须先读取并执行 `$paper-figure-draw` Skill**（架构/流程/布局图走 HTML/SVG → Chrome 矢量 PDF，实验数据图走 Matplotlib `safari_plotkit.py` 原生 PDF），先核对当前模板实际 `\textwidth` 与 `\columnwidth`（`acmart` `sigconf` 典型参考为跨栏 `504 bp`、单栏 `240 bp`，并用 `figcheck.py --tex-pt` 精确换算），经零 ERROR 硬门禁与未参与该图绘制的独立模型盲审后，将单页矢量 `final.pdf` 直接嵌入 LaTeX `\includegraphics`，且 `final.caption.txt` 与 LaTeX `\caption{}` 逐字一致。关键首图、框架图与主实验图默认按 `$paper-figure-draw` `variants` 协议开展跨厂商多画手构图对抗与双模式拼版选优。

论文有图或图注时，逐图核查以下条目；仅提供纯文本草稿或处于研发留白阶段时，同步给出精确槽宽与图位留白规格：

1. **紧邻引用放置**：每张图应尽量紧跟首次引用它的段落之后出现。
2. **完全自解释**：读者不看正文、只看图本体+图例+图注，就能抓到核心想法与数据含义。
3. **清晰易读、零代码代号泄露**：字号够大、间距清晰、标注完整；**严禁把脚本/CSV 内部配置代码、压缩简称或斜杠黑话（如 `M16:1`、`DS1/5`、`DSA32`、`5 层/级`、`浅流水级`、`eta_slope`）直接放进坐标轴、图例或正文**，须转译为外行能懂的机制短语；横轴放不下时优先改横向柱图；流程图用 ①②③ 与正文一一对应。
4. **先解释图，再给观察**：正文必须先说清图展示了什么、指标定义与坐标轴含义（含截断起点或归一化基准），再给出 Key Observations。
5. **评测图配均值并加粗**：多负载评测图应包含平均项（如 **AVG** 或 **GMEAN**）并在视觉上加粗突出；缺失时提醒作者补充。
6. **图文命名一致**：图内文字、坐标轴、图例与正文术语必须完全一致（避免正文写 `PTW Cost Predictor` 而图内写 `PTW Cost Estimator` 或图题写 `省算保留率` 而图注写 `免重算算量保留率` 这类漂移）。
7. **反直觉数字必补最小算术桥**：凡出现跨单位变化或反直觉倍率跃迁（如“8 份 → 23 块 = 1.44×”），图内与正文须显式给出“单位换算 + 分项加和”最小推导，不跳步甩结论。
8. **公式章配纯符号机理图**：核心分段或双约束权衡方程应在机制设计章配一张**零具体实验数值的纯符号机理图**，与后文实验数值图结构镜像呼应。
9. **决策全景图“总体路线 + 边界条件”分层**：多维选型/决策类全景图应采用“顶栏总体结论 + 中栏简洁分流 + 底栏关键边界条件条带”版式，把多维触发条件从主干括号中抽离出来；图内文字一律用平实技术术语，禁用写作脚手架词与生造比喻。

### 第四层：九律与九技的句段级润色

按 SAFARI 核心九律与九条实操细节逐段改写，并区分中英文语法适配：

| 原则 | 英文论文执行要求 | 中文论文适配要求 |
|---|---|---|
| **1. 读者视角** | 首现术语立即给出括号定义或直觉说明；每段首句点明主题，减少跨段回查负担 | 同左；补足对象角色与因果桥梁，不假定读者熟悉作者上下文 |
| **2. 先总后分** | 节首/段首给 Overview 和 Roadmap，再展开分量与边界条件 | 同左；先给总判断或总结构，再分层展开细节 |
| **3. 显性洞察** | 显性写出 `The key idea is...`、`Our goal is...`、`We observe that...`、`We conclude that...`；善用加粗引导词 | 用加粗段首词或显性引导句直接标出核心问题、关键洞察、设计目标与结论 |
| **4. 简单短句** | 拆分冗长嵌套从句，避免把无关意思强行拼进同一句；尽量控制在 25–30 词内 | 拆解过长修饰链与多逗号流水句，每句只推进一个核心动作或判断 |
| **5. 一般现在时** | 论文为永恒文本，全文默认用一般现在时（`propose`、`shows`、`reduces`、`observe`）；仅明确指历史时点或特定已发生事件时用过去时 | 中文无时态屈折，避免多余的“曾/已经/将会”等时间赘词，保持客观当下陈述 |
| **6. 单数表概念** | 阐述通用概念优先用单数（`A computer is...` / `A larger TLB has...` 优于复数泛指） | 用明确的单指对象说明机制（如“每次页表遍历需访问……”，避免笼统堆砌“各类/诸多”） |
| **7. 方法论组织** | 消灭 `Also,`、`In addition,`、`Moreover,` 堆砌的流水账；改为**先报数量再逻辑分组**（`has three advantages. First, ... Second, ... Third, ...`），按重要性降序，同类段落保持平行结构 | 消灭连续「此外/另外/而且/并且」平铺；改为“共有 N 点：第一……第二……第三……”，按主次排序，并列小节结构镜像对齐 |
| **8. 主动语态** | 优先主动语态，凸显动作主体并缩短句长（`The MMU consults PTW-CP` 优于 `PTW-CP is consulted by the MMU`） | 少用“被……所……/由……进行……”等欧化被动和动作名词化，直接写“某模块执行某动作” |
| **9. 精准用词与固定好表达** | 删去冗余词（Tip 3，如 `More recently`、`in order to`、`due to the fact that`）；统一术语（Tip 5）；反复复用优质固定句式（Tip 6）；**对比时用 `In contrast`，绝不把 `On the other hand` 当“相比之下”用（Tip 9）** | 删去空洞铺垫与虚词；同一概念全篇一词到底；对比差异明确用“相比之下/与之相反”，不滥用含糊的“另一方面” |

### 数学建模与中文可读性四项补充门禁

针对 AI 起草和建模/分析类中文技术论文的高发问题，句段润色时须同步执行四项硬门禁：

1. **公式符号“先定义、就近释义、防看反”**：每个公式符号首次出现（及跨段用于新核心方程时）须紧邻给出中文含义与单位；删去全篇仅用一次的孤立符号；严禁易视觉看反的数值换算式（如 `$C_{\text{GB}}=1000\,C_{\text{TB}}$` 改写为“单位 GB，按十进制 $1\text{ TB}=1000\text{ GB}$ 换算”）。
2. **陈述式学术语体与单向引用**：章节标题与设计/结果/结论正文一律禁用问号与设问句；设计/建模章严禁前向引用或剧透后文实验结果、洞察编号或采购结论（保留章首 1 句路线图与附录证明指针）。
3. **多字名词朗读测试与防生造浓缩词（Read-Aloud Gate）**：连续堆砌 ≥6–7 字且含“率/比/量/度”的拗口名词（如“免重算算量保留率”“索引器密度斜率比”）必须拆回自然短语或顺口短名（如“收益保留比例”“长程算量占比”），并在首现给出直白定义；同时严禁反向矫枉过正，把正常工程词压成两字/四字生造黑话（如 `盘宽`、`步时`、`写穿`、`总费`、`减容`、`控量`、`省算保留率`）。
4. **反代码代号泄露与摘要剪枝**：禁止脚本标签、裸下划线变量（如 `eta_slope`、`m_io` 未入公式）和斜杠缩写（如 `5 层/级`）进入正文；摘要不堆长括号补充，次要边界与特例统一下沉正文。

### 第五层：三道固化终检关卡（Check 1 机械门禁 + Check 2 零背景盲审 + Check 3 中文用词自查）

润色完成后，不得仅凭作者本人顺读草草收尾，必须依次通过以下固化检查：

**Check 1：机械挑刺门禁（先机器后人工）。** 运行升级版 `scripts/paper_lint.py`（有图件目录时加 `--captions-dir`），清零可程序检出的硬伤：
- 标题与非引言正文问号（`academic-question-mark`）、设计/建模章前向剧透（`design-forward-ref`）；
- 公式未就近释义或孤立单次符号（`math-symbol-definition`）；
- 脚本代号、斜杠简称、裸下划线变量与连缀拗口名词（`jargon-and-code-leak`）；
- 摘要长括号补丁与正文非局限节防御性补丁套话（`audit-patch-and-paren-bloat`）；
- 列表编号重复/跳号、相邻重复词、图号连贯性与图注逐字同步（`figure-seq-and-captions`）、参考文献格式（`bib-format`）；
- **PDF 交付目录硬门禁**：凡产出 PDF，必须运行 `scripts/check_pdf_toc.py` 校验书签完整性：默认双栏 arXiv / 顶会版使用 `--tex main.tex --no-inline-toc` 校验完整多级 PDF 侧边栏书签大纲；仅单栏内部长文同时校验侧边栏书签与内嵌可点击目录（详见下文「arXiv / 顶会双栏 LaTeX 与 PDF 交付规范」），禁止交付无书签大纲 PDF。

**Check 2：跨厂商顶级 AI 零背景盲审（Fresh-Eyes Gate，默认至少两家厂商对抗）。** 按 [多厂商顶级 AI 对抗协议](references/multi-vendor-adversarial.md)，必须派发**另一家顶级厂商 AI**（例如主控为 Google Gemini 旗舰时，派发 OpenAI GPT/Codex 旗舰；可按需再叠第三家厂商）在无主控草稿推理过程污染的全新独立上下文中盲审**摘要 + 全部图件与图注 + 核心建模章与决策结论章 + 编译后的双栏 PDF 页面图像**，强制核查六张清单并记录状态（`pass / issues / failed`，绑定产物 SHA-256）：
1. **黑话与代号清单**：不看代码或未学过该细分方向就看不懂的词、缩写或坐标标签；
2. **绕口与括号清单**：读起来拗口的多字名词、生硬直译定语或打断主干阅读的过长括号；
3. **算术与逻辑跳步清单**：缺少单位换算或中间加和步骤的反直觉数字/倍率变化；
4. **可删支线与审计补丁清单**：与核心结论无关、仅因回应某条边角质疑而硬塞进正文的诊断点与防御性免责句——**确认无关即整段删除**；
5. **结论分层与元写作脚手架泄露清单**：核查新增建模维度在摘要、结论章与决策图中是否按“总体结论 + 关键边界条件 + 附录对照表”组织，**同时拦截把写作方法论自我说明写进正文的脚手架残留**；
6. **双栏 LaTeX 排版、留白与锚点双账本核验清单**：抽查渲染后的双栏 PDF 页面，拦截作者/单位署名错漏、标题断行撕裂词组、表格/公式越界溢出、中文字体缺字方块、图文编号错位；核对当前阶段应保留的迭代留白（研发锚点模式）或必须清零的留白（终稿模式）；在研发锚点版中同步复查实验演进表的时间/耗时真实性、相对基线 `1.0×` 性能演进图是否严守同负载口径且完整标注实验类型符号（含 DFX/消融/负结果）与可复算的理论性能上限，以及 PDF 语义化版本日志是否连续编号且真实反映本轮改动。

**Check 3（中文论文必选）：联动 `$chinese-wording-polish`（克制正式档）用词自查。** 中文技术/学术论文在通过 Check 1 与 Check 2 后、编译终版 PDF 前，必须联动执行 `$chinese-wording-polish`（克制正式档，英文论文跳过本步）：
1. **运行初筛并按八大规则语义润色**：若本机已安装 `$chinese-wording-polish`，先读取其 `SKILL.md` 并运行自带 `scripts/wording_lint.py` 定位高频问题，再结合上下文清除 AI 自造浓缩词（如 `盘宽`、`步时`、`单步步时`、`总费`、`写穿`、`减容`、`控量`、`估写`）、英文硬直译与生僻隐喻（如 `崖壁`、`朴素`、`下沉`、`缩放模型`、内存容量语境下的 `溢出`）、半文言单字压缩（`据此`、`须配`、`压至`、`提至`、`无须`）、多重斜杠复合单位（如 `GB/s/机`、`GB/s/卡`）、超长定语火车与冗余中英括号翻译（面向技术读者直接写 `SSD`、`KV Cache`、`MFU`）。
2. **严守克制正式档与事实零漂移**：不引入聊天口语或网络热词，不改动任何已核验数值、对比基线、前提条件、公式定义与表格结构；涉及图注改词时同步更新对应 `final.caption.txt`。
3. **双门禁复检后再出终版 PDF**：用词润色落盘后，必须**同时复跑 `wording_lint.py` 与 `scripts/paper_lint.py`**，确认 `wording_lint.py` 高优先级问题归零且 `paper_lint.py` 维持零严重、零提示、零非长句告警，再执行最终 PDF 编译与 `scripts/check_pdf_toc.py` 目录校验。

## 使用机械挑刺脚本与 PDF 目录校验

审校或定稿 `.tex`、`.md`、`.txt`、`.bib` 文稿时，优先运行自带脚本完成自动化机械初筛（`paper_lint.py` 仅依赖 Python 标准库）：

```bash
python3 scripts/paper_lint.py draft.md
python3 scripts/paper_lint.py --captions-dir paper_figures_studio_v2 draft.md
python3 scripts/paper_lint.py --lang en --max-en-words 35 draft.tex
python3 scripts/paper_lint.py --terms "PTW-CP:PTW Cost Estimator,L2 TLB:L2-TLB" draft.tex
python3 scripts/paper_lint.py --bib refs.bib draft.tex
python3 scripts/paper_lint.py --json draft.md
python3 scripts/paper_lint.py --selftest
# 中文论文 Check 3 联动（调用同仓库 chinese-wording-polish 初筛脚本，克制正式档）
python3 ../chinese-wording-polish/scripts/wording_lint.py draft.md
```

### arXiv / 顶会双栏 LaTeX 与 PDF 交付规范（默认必选）

完整模板、字体配置、作者/AI 署名及排版细则见 [arXiv 与顶会双栏 LaTeX 排版规范](references/latex-arxiv-template.md)。凡编译或交付论文 PDF，必须严格遵守以下规范：

1. **默认采用 arXiv / 顶会可采纳的 LaTeX 双栏格式**：英文论文默认参照 *Victima*（`arXiv:2310.04158`，`\documentclass[sigconf,nonacm,screen]{acmart}`）；**中文论文默认采用 `\documentclass[sigplan,10pt,nonacm,screen]{acmart}` + `xeCJK`（`Scale=0.95`、正文 `10pt / 14.0pt` 舒展行距、`24pt` 栏距、表格 `\small`/`\footnotesize`）**，在保持 `505.89pt ≈ 504 bp` 跨栏图槽宽完全一致的前提下，彻底避免英文 `9pt/10pt` 对满格汉字造成的过小过密压迫感（指定 IEEE 会议时切换 `IEEEtran`）；编译引擎优先使用 `tectonic` 或 `xelatex`，严控零缺字乱码与 Overfull `\hbox`。
2. **分版本署名与显性留白规范**：按 [arXiv 与顶会双栏 LaTeX 排版规范](references/latex-arxiv-template.md) 区分**研发协作版**（人类作者 + 协作 AI 与对应公司分工）、**正式 arXiv 投稿版**（正式 `\author{}` 仅列人类作者，AI 贡献写入首页披露脚注或致谢）与**顶会投稿版**（遵照 CFP 匿名与披露规范）。研发锚点迭代阶段统一使用双参数宏 `\openGap{类型}{具体事项}` 显性标出待补实验或待调研缺口；终稿切至 `\draftgapsfalse` 时，任何残留 `\openGap` 均触发编译报错，防止悄悄掩盖未闭环事项。
3. **直插 `$paper-figure-draw` 矢量 PDF**：先从当前模板实测 `\textwidth` 与 `\columnwidth`（`acmart` `sigconf` 典型参考为跨栏 `504 bp`、单栏 `240 bp`），由 `$paper-figure-draw` 配合 `figcheck.py --tex-pt` 产出单页矢量 `final.pdf` 直插 LaTeX `\includegraphics`；宽表用 `table*` + `booktabs` + `tabularx` 防越界。
4. **PDF 侧边栏书签大纲硬门禁（及单栏长文双层目录）**：
   - **默认双栏 arXiv / 顶会版**：启用 `hyperref` 多级书签（`bookmarks=true,bookmarksnumbered=true`），遵循顶会惯例不在正文强插目录页，编译后必须通过 `scripts/check_pdf_toc.py` 校验全部一/二级章节与附录书签完整且页码单调递增。
   - **单栏内部报告/长文特例**（仅当用户明确要求单栏阅读版时）：除侧边栏书签外，须在摘要后、第一章前附带可点击内嵌目录（含真实页码与内部跳转链接）。
5. **逐页视觉验收**：编译后须渲染页面图像（`pdftoppm` 或 PyMuPDF）实际核验首页、图表页、宽表页、公式页与末页双栏均衡，严查**中文阅读呼吸感**（正文 `10pt / ~14pt`、杜绝 7pt 密压宽表）与**连排图表题注“内紧外疏”**（题注紧贴自身图/表 ≤ 5 pt，相邻浮动体间距 ≥ 18–20 pt，防题注视觉误归属相邻图表），并交异构厂商 AI 完成终审抽查。

交付 PDF 前必须运行目录硬门禁校验：

```bash
# 默认：校验双栏 LaTeX 论文 PDF 的多级侧边栏书签大纲（与 main.tex 章节标题直接对账）
uv run --no-project --with pymupdf python3 scripts/check_pdf_toc.py paper.pdf --tex main.tex --no-inline-toc

# 若由 Markdown 导出单栏研究长文 PDF，校验侧边栏书签 + 内嵌可点击目录双层完整
uv run --no-project --with pymupdf python3 scripts/check_pdf_toc.py paper.pdf --md paper.md

# 若导出的 PDF 缺失侧边栏书签大纲，按 Markdown/TeX 标题层级自动匹配页码并原子注入
uv run --no-project --with pymupdf python3 scripts/check_pdf_toc.py paper.pdf --tex main.tex --inject-outline --no-inline-toc

# 运行脚本内置自测
uv run --no-project --with pymupdf python3 scripts/check_pdf_toc.py --selftest
```

理解脚本职责边界：

- 脚本负责 **16 条机械规则初筛**：非方法论平铺词（`laundry-list`）、`on the other hand`/孤立“另一方面”（`on-the-other-hand`）、冗余填充词（`filler-words`）、长句（`long-sentence`）、英文被动语态与过去时漂移（`passive-voice`/`past-tense`）、罗马数字列表编号（`roman-sequence`）、相邻重复词（`duplicate-word`）、术语与图引风格一致性（`term-consistency`）、BibTeX 格式（`bib-format`），以及新增的学术问号（`academic-question-mark`）、设计章前向剧透（`design-forward-ref`）、公式符号未释义/孤立符号（`math-symbol-definition`）、代码代号/斜杠简称/拗口长名词（`jargon-and-code-leak`）、摘要括号与防御性补丁膨胀（`audit-patch-and-paren-bloat`）、图号连贯与图注同步（`figure-seq-and-captions`）。
- 脚本**不能替代语义与结构判断**：结构逻辑、洞察与结论分层、实验归因深度与图件视觉美观仍须人工与 Check 2 盲审完成。
- 零告警仅说明未触发上述机械规则，不代表论文已经达标。

## 输出规范

根据所选模式清晰交付，不输出冗长过程流水账：

1. **研发锚点迭代模式**：
   - 先交付最新编译的双栏 LaTeX PDF（标明当前语义化版本号）与可复现源码路径（含本次新增/更新的 `$paper-figure-draw` 图件及相对基线 `1.0×` 性能演进图）；
   - 紧接给出 **本轮闭环项**（已填补的留白、新增实验账本条目与 PDF 版本跃迁说明）与 **剩余显性留白清单**（按优先级列出待补实验、待调研基线、待验证假设，直接作为下轮和用户/协作 AI 交互的任务单）；
   - 附上本轮多厂商 AI 对抗评审摘要与状态（模型、厂商、产物 SHA-256、`pass / issues / failed / single-vendor-fallback`；降级稿不得宣称跨厂商终审通过）。
2. **润色定稿模式**：
   - 先交付零留白的双栏 LaTeX 源码、编译 PDF（或修订文稿）与改动摘要（3–6 条，按宏观结构 / 章节模板 / 句段风格 / 排版与挑刺归类）；
   - 附上 `$paper-figure-draw` 图件体检结果、`paper_lint.py` / `check_pdf_toc.py` 门禁结果与跨厂商 AI 终审签收状态。
3. **诊断体检模式**：
   - 先给出 1 段总评（聚焦标题、摘要、引言说服力与最核心的结构短板）；
   - 按“阻断录用级 → 显著影响可读性 → 逐字挑刺细节”三档列出具体问题，每条附短引文定位、违反原则、修改方案与可直接替换的示例句。
4. **结构重构模式**：
   - 先输出六要素主线卡片，再落盘为双栏 LaTeX / Markdown 结构化骨架，并在缺少事实处明确标注 `[待补：...]` 留白。

## 来源与参考

- 核心方法论来源：ETH Zürich SAFARI Research Group，《Writing Resources/good paper》（SafariWiki，Onur Mutlu 撰写与维护）。
- 顶会范例对照：Konstantinos Kanellopoulos 等，*Victima: Drastically Increasing Address Translation Reach by Leveraging Underutilized Cache Resources*，MICRO '23（DOI `10.1145/3613424.3614276`，`arXiv:2310.04158v3`）。
- 配套参考文档：
  - 逐章句式与结构模板：[references/section-templates.md](references/section-templates.md)
  - 顶会正反实证案例：[references/victima-exemplar.md](references/victima-exemplar.md)
  - arXiv / 顶会双栏 LaTeX 排版规范：[references/latex-arxiv-template.md](references/latex-arxiv-template.md)
  - 多厂商顶级 AI 对抗与盲审协议：[references/multi-vendor-adversarial.md](references/multi-vendor-adversarial.md)
  - 长期研发锚点双账本与性能演进规范：[references/living-anchor-ledger.md](references/living-anchor-ledger.md)
- 强制联动下游 Skill：画图与印刷体检联动 `$paper-figure-draw`；中文终稿用词自查联动 `$chinese-wording-polish`（克制正式档）。
