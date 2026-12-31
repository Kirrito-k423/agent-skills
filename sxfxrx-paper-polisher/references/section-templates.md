# SAFARI 论文逐章写作与润色模板

本参考文档将 SAFARI《Writing Resources/good paper》的章节规范细化为可执行的检查项与中英文句式骨架，供重构或精修具体章节时查阅。使用模板时**必须结合论文本身事实特化**，不得为了套模板编造数据或塞入无关小节。

---

## 1. 标题（Title）与逻辑断行（Tip 7）

- **结构建议**：`系统/方法名：核心量化或定性收益 + 关键切入手段`（例如 *Victima: Drastically Increasing Address Translation Reach by Leveraging Underutilized Cache Resources*）。
- **逻辑断行检查（Tip 7）**：双栏或单栏排版导致标题换行时，检查断点是否落在完整语义短语边界，避免把修饰语与中心词硬拆到两行。
  - 合理断行：`Victima: Drastically Increasing Address Translation Reach` / `by Leveraging Underutilized Cache Resources`
  - 避免断行：`Victima: Drastically Increasing Address Translation` / `Reach by Leveraging Underutilized Cache Resources`

---

## 2. 摘要（Abstract）六步推进模板

摘要必须在极短篇幅内完整走通“问题 → 重要性 → 现有短板 → 目标与核心思想 → 高层机制 → 关键结果”，不藏结论。

| 步骤 | 写作任务 | 英文骨架参考 | 中文骨架参考 |
|---|---|---|---|
| 1. 问题与重要性 | 第一句点明瓶颈及成因，不绕泛泛大背景 | `[X] is a performance bottleneck in [workloads] due to [root cause].` | `[X] 因 [根因] 成为 [负载/场景] 的关键性能瓶颈。` |
| 2. 现有路线与短板 | 将已有方法归为 2–3 类，成组点出根本缺陷 | `[Problem] can be reduced by (i) [Approach A] or (ii) [Approach B]. Unfortunately, both solutions have significant drawbacks: [A drawbacks], and [B drawbacks].` | `现有方案主要分为（一）[路线 A] 与（二）[路线 B]，但二者均存在根本代价：[A 的代价]；[B 的代价]。` |
| 3. 本文方案与目标 | 亮出系统名、一句话目标和定位 | `We present [Name], a new [property] mechanism that [goal] by [high-level leverage].` | `本文提出 [名称]，一种 [关键属性] 机制，通过 [高层切入点] 实现 [核心目标]。` |
| 4. 核心思想（Key Idea） | 显性写出唯一主干创意 | `The key idea of [Name] is to [core idea], thereby [direct benefit].` | `[名称] 的核心思想是 [核心做法]，从而在不引入 [代价] 的前提下实现 [直接收益]。` |
| 5. 高层机制（Components） | 报出组件数，按 `First / Second` 分组讲目标 | `[Name] has two main components. First, [Component 1] [does X] to [goal 1]. Second, [Component 2] [does Y] by considering (i) ... and (ii) ...` | `[名称] 包含两个核心组件：第一，[组件 1] 通过 [做法] 解决 [子问题]；第二，[组件 2] 综合（一）……与（二）……以实现 [目标]。` |
| 6. 关键结果与代价 | 报出核心指标提升、对比基线、覆盖负载与开销 | `Our evaluation results show that [Name] improves [metric] by [X%] over [baseline] and by [Y%] over [SOTA], across [N] workloads, while incurring only [Z%] overhead.` | `在 [N] 类负载上的评测表明，[名称] 相比 [基线] 和 [最优对比方案] 分别将 [指标] 提升 [X%] 与 [Y%]，且仅引入 [Z%] 开销。` |

### 摘要剪枝四禁令（防黑话与括号膨胀）

1. **禁自造黑话与缩略语**：摘要中不堆砌只有读完正文才懂的内部词（如“零暴露卸载比例”“介质分岔定律”“主流工况”），全部换成领域外读者能直觉理解的白话表达。
2. **禁把多步方法压成一句长流水句**：3–4 步方法框架建议用 `1. / 2. / 3. / 4.` 单行短句展开，每步只说清“干什么 + 产出什么”。
3. **禁塞括号补丁与边缘例外数字**：二阶通信开销、单点例外、反例明细与长括号条件解释统一下沉正文，摘要只留最硬核的主干趋势与顶层结论。
4. **禁生硬直译定语**：将“8 比特块级浮点 MXFP8 压缩”之类生硬堆砌改为自然技术表述（如“叠加 MXFP8 的激活值量化”）。

---

## 3. 引言（Introduction）扩展模板

引言与摘要**共享同一条逻辑主线**，但每一环都须扩展背景、具体证据、前向小节指针与末尾贡献列表：

1. **开篇定调（1 段）**：问题是什么 → 为什么现代趋势使其越来越严重 → 为什么必须解决（必要时配动机图）。
2. **现有方案分块解剖（2–3 段）**：先一句话归类现有路线，再用**加粗段首标题**逐类拆解缺陷，并用 `First / Second / Third` 分条论证，段尾给出定量分析小节指针（如 `Section 3.1 provides a detailed quantitative analysis of ...`）。
3. **机会与洞察（1 段）**：以 `Opportunity: ...` 领起，点出为何可以绕开旧方案权衡，同时正面回应读者立刻会想到的潜在隐患（`One potential pitfall of this approach is ... However, as we show in §3, ...`）。
4. **明确目标（1 段）**：以 `Our goal in this work is to ... We aim to design a practical technique that: (i) ..., (ii) ..., (iii) ..., and (iv) ...` 写清可检验的设计约束。
5. **核心思想与机制（1–2 段）**：`To this end, we present [Name]...` → `The key idea of [Name] is...` → 两到三个组件概述 → `Key Mechanism.` 简述触发时机与端到端流程。
6. **关键实验结果（1 段）**：以 `Key Results.` 领起，先交待评测平台与负载规模，再声明总数（如 `Our evaluation yields four major results. First, ... Second, ... Third, ... Fourth, ...`），明确每个数字的对比基线与开销。
7. **主要贡献（Contributions，3–4 条列表）**：以 `This paper makes the following major contributions:` 开头，每条对应一类不可替代的贡献（新机会/观察、新机制设计、系统评测发现、开源/可复现产物）。

---

## 4. 背景（Background）与动机（Motivation）

### Background 润色检查点

- 假定读者不懂本细分方向：把后面机制和评测依赖的所有概念、缩写和数据结构一次讲清。
- 涉及多步流程或硬件结构时，配清晰架构/流程图，并在图中用编号步骤（① ② ③…）与正文句子一一对应。
- 保持克制：只讲理解本文所必需的背景，不写教科书式泛泛综述。

### Motivation 润色检查点

- 用一手实测数据同时论证两件事：① **问题的真实严重性**（例如瓶颈占总周期比例、长尾延迟分布）；② **已有路线的定量天花板与本文路线的可行机会**。
- 每个子实验图都应遵循“解释图 → 观察 → 结论”的推进节奏，避免把动机图扔给读者自己猜。
- **硬性收尾规则**：Motivation 章节末尾（可单设 `Our Goal` 小节）**必须重申本文目标、设计约束与核心切入点**，顺滑过渡到机制总览。

---

## 5. 关键观察（Key Observations）与机制设计（Mechanism & Implementation）

### Key Observations / Insights（关键观察与趋势洞察）

- 先给总体概览（共有几条关键观察、来自什么分析对象）。
- **每条观察 = 现象描述 + 对应洞察（Insight） + 对设计的启示**。删去没有推导出设计含义的纯现象罗列。
- **分析/建模/选型类论文硬性拆层**：必须将 **客观规律洞察（Insights：只讲物理趋势、数量级与共性现象，回答“为什么会这样”）** 与 **可执行工程决策（Actionable Conclusions：回答“应该怎么办”）** 分章或分节彻底解耦，避免“趋势”与“处方”混写在一处。
- **多维复杂决策的分层收束模板（总体结论 + 关键边界条件 + 附录对照表）**：当研究同时引入多个建模维度（如多类调度、多层缓冲约束、细粒度算子/架构分型）时，严禁落入两种极端——既不能把新维度全塞进旧结论的括号里（导致读者觉得“模型变细了但结论没变”），也不能展开笛卡尔积式的 `if-else` 分情况菜单（导致读者看不到一句主趋势）。须按三层组织：
  1. **总体结论**：章首与摘要先用 1 句话定出大方向，并直接说明该总体路线在多维建模检验下保持稳健。
  2. **2–4 条关键边界条件**：把多维交互提炼为 2–4 条彼此独立、每条 1 句话的触发条件（写清“什么条件下硬件或策略档位会改变”），并在决策全景图底栏单设条带集中呈现。
  3. **附录对照表**：将完整的多维交叉对照矩阵与逐模型细粒度配方收入附录附表，正文只给自然指针（如“见附表 A3”）。
  - **硬性禁令（拆掉写作脚手架）**：上述分层只用于内部组织文章，**严禁把“采用三层决策结构”“一条主航道”“换档开关”“细表沉附录”“为兼顾一目了然与滴水不漏”等元写作话术或生造比喻写进论文标题、正文或图内**；写完后须以自然平实的技术语言呈现。

### Mechanism（设计总览 → 详细设计）、数学建模与 Implementation

1. **先总览（Design Overview）**：
   - 重申核心思想与主要组件及其各自目标。
   - 用一张“Baseline vs 本文方案”的高层对比图，讲清各组件如何串联闭环。
   - **必给路线图（Roadmap）**：进入详细设计章首，用一句话预告后续各小节要讲什么及顺序（如 `We describe in detail (i) ..., (ii) ..., (iii) ..., and (iv) ...`）。
2. **再细节（Detailed Design & Implementation）**：
   - 每个小节依然遵循“小节高层目标 → 核心结构/公式/伪代码 → 边界与正确性处理（如一致性、维护操作、开销）”。
   - **平行对称结构（Rule 7）**：结构相似的分支流程（例如 Miss 路径与 Eviction 路径、原生模式与虚拟化模式、全刷与按 ASID 刷）必须采用一致的段首命名、一致的叙述顺序和一致的动词句式。
3. **数学建模与公式章节专项规范**：
   - **公式为趋势服务，不炫复杂度**：正文主线严控核心符号预算（建议 5–8 个），每节只保留能直接推导后续规律的简化方程；完整定理、极端边界条件与数学证明统一沉入附录。
   - **纯符号机理图配套**：涉及双约束权衡、分段线性拐点或窗口重叠方程时，在本节配一张**纯符号、零实验数值**的机理示意图，与后文实验数值图形成结构镜像。
   - **符号“先定义、就近释义、防看反”**：每个符号首现（以及跨段再次用于新核心方程时）须紧邻给出中文含义与单位；剔除全篇仅出现一次的孤立符号；避免写出易视觉看反的数值换算式（例如不写 `$C_{\text{GB}}=1000\,C_{\text{TB}}$`，而写“其中 $C_{\text{GB}}$ 为峰值容量，单位 GB，按十进制 $1\text{ TB}=1000\text{ GB}$ 换算”）。
   - **严守陈述式语体与单向引用**：设计/建模章全部小节标题与正文禁用问号；严禁前向引用或剧透后文实验结果、具体负载数据、洞察编号或采购结论（仅允许回指前文、章首 1 句路线图及附录证明指针）。

---

## 6. 评测方法（Methodology）

- **简明但完备**：让审稿人能判断实验是否公平、可复现，而不淹没在琐碎脚本细节里。
- 推荐四块组成：① 实验平台/模拟器与关键扩展项（编号列出）；② 基准系统配置表；③ 负载集合与数据集规模表（含筛选标准）；④ 所有对比系统的统一命名与清晰定义（含理想/乐观上限与现有 SOTA）。

---

## 7. 实验结果（Results）五步核心模板

SAFARI 规范最强调的方法论模板。几乎所有实验图都应按以下五步组织，再在每条观察中注入深入的根因解释与机制洞察：

### 英文五步骨架（源自 SafariWiki）

```text
[1. Goal]
To show [claim / aspect], we evaluate [target mechanism / hypothesis].

[2. Setup]
We conduct [experiment / comparison across X workloads and Y baselines under Z conditions].

[3. Figure Explanation]
Figure XXX shows [what is plotted, exact metrics, normalization/baseline, x-axis and y-axis meanings].

[4. N Major Observations — Descending Order of Importance]
We make N major observations.
First, [most important finding with concrete numbers] because [causal reasoning / mechanism insight].
Second, [second most important finding] due to (i) [reason 1] and (ii) [reason 2].
...
Finally, [additional notable trend or corner case and why it happens].

[5. Major Conclusion]
We conclude that [high-level takeaway supported directly by the figure].
```

### 中文五步骨架

```text
[1. 实验目标]
为验证 [待证主张]，本节考察 [核心机制/关键权衡]。

[2. 实验设置]
我们在 [负载/硬件/约束条件] 下对比 [方案列表] 的 [目标维度]。

[3. 图表说明]
图 X 展示了 [展示对象]，横轴为 [含义]，纵轴为 [指标、单位及归一化基准]。

[4. 按重要性降序的 N 条关键观察]
由此得到 N 条核心观察。第一，[最重要结论与具体数字]，原因在于 [底层机制解释]。
第二，[次重要发现]，主要源于（一）[原因 1] 与（二）[原因 2]。
……
最后，[边界现象或特定负载特征及其成因]。

[5. 阶段结论]
综上可知，[紧扣本图证据的高层结论]。
```

### 润色实验节的常见雷区

- **只报数字不讲原因**：出现 `X improves Y by 20%` 后必须追问“为什么？”，结合机制或下一张分解图（breakdown）给出因果解释。
- **重要发现埋在末尾**：永远把最重要的主结论放 `First`，把次要或单负载特例放后面。
- **跳过图说明直接下结论**：不要假设读者已看懂纵轴归一化基准、截断起点或图例缩写。
- **审计补丁膨胀（Audit-Patch Bloat）**：遇到审稿或自检对某个边缘诊断点/支线实验提出边界质疑时，先评估该数据点是否支撑主结论；若无关，直接删去该支线与对应图元，严禁靠堆砌多层“非独立检验 / 尚待消融 / 仅供参考”防御性括号把正文写成法务免责书。

---

## 8. 相关工作（Related Work）成组对比模板

SAFARI 规范严禁把相关工作写成“A 做了 X；B 做了 Y；C 做了 Z”的逐篇读书笔记。必须按“三步开篇 + 主题归类 + 成组对比（compare in bulk）”重写：

### 固定三步开篇

1. **首创定位句**：`To our knowledge, [this is the first paper / Name is the first mechanism] to [distinctive contribution].`（中文：`据我们所知，本文首次……`）
2. **已定量对比声明**：`We have already [extensively / comprehensively] compared [Name] to [key baselines / SOTA] in §X and §Y.`（中文：`本文已在第 X、Y 节与……进行了系统定量对比。`）
3. **本节分类路线图**：`In this section, we [describe / qualitatively compare Name to] other related works in [Category A], [Category B], and [Category C].`（中文：`本节从 [类别 A]、[类别 B] 与 [类别 C] 几个方向定性对比其他相关工作。`）

### 主题分组与成组对比句式

- 每个主题单设加粗引导段落或小节：
  - **归类概括**：`Many prior works [solve problem X] by [common approach] [1–8].`（必要时仅挑 1–2 篇代表作简要举例 `For example, ...`）
  - **成组比较**：`Compared to these works, [Name] [core advantage / lower cost / no software changes] because [fundamental reason], as we show in §Y.` 或 `[Name] is orthogonal/complementary to these techniques because ...`
- 只有在某一篇高度相近的论文必须单独区分差异（如同一架构方向的最接近前作）时，才做单篇对比。

---

## 9. 结论（Conclusion）

- 紧凑重申四件事：① 问题痛点；② 本文提出的方法与核心思想；③ 最关键的评测结论；④ 工程/学术落地意义。
- 避免写成摘要的机械复制粘贴，也避免引入正文未出现的新主张、新数字或长篇自我贬低式局限清单。

---

## 10. SAFARI 九技与七项扩展检查表（Tips 1–16）

| 编号 | 规则 | 审校与润色检查动作 |
|---|---|---|
| **Tip 1** | 图表讲故事 | 图大而清晰、紧邻首引、图注图例完全自解释、先讲图再给观察、评测图加粗 **AVG / GMEAN** |
| **Tip 2** | 参考文献规范 | 核对作者全名/缩写统一、会议/期刊名统一（如全篇统一 `In ISCA, 2023`）、缩写词大小写保护（BibTeX 用 `{}`） |
| **Tip 3** | 删除冗余词 | 删去 `More recently`、`in order to`、`due to the fact that`、`it is worth noting that`、`basically`、`a number of` 等无信息填充语 |
| **Tip 4** | 坚持一般现在时 | 将正文中不必要的过去时（`proposed`、`showed`、`observed`、`evaluated`）统一回一般现在时 |
| **Tip 5** | 命名全篇一致 | 统一系统名、模块名、缩写、连字符与大小写，**跨正文、图内标签、图注、表头、公式同步核对** |
| **Tip 6** | 复用优质固定表达 | 选定精准清楚的学术短语并在全篇稳定复用，不要为了“避免重复”强行换成蹩脚近义词 |
| **Tip 7** | 标题逻辑断行 | 核对论文标题与节标题换行处不撕裂固定词组 |
| **Tip 8** | 零基础逐字挑刺 | 换上“一无所知”的眼睛重读全篇：抓编号重复/跳号、图引错位、拼写错误、词义模糊与逻辑跳步 |
| **Tip 9** | 严禁误用 `on the other hand` | 凡表达对比转折而非“同一事物的另一面”时，一律改用 `In contrast,`（中文对应“相比之下，”） |
| **Tip 10** | 零代码泄露与朗读测试 | 拦截脚本配置代号（如 `M16:1`、`DS1/5`）、斜杠黑话（如 `5 层/级`）、裸下划线变量与连缀 ≥7 字的拗口名词，统一转译为外行可读短语 |
| **Tip 11** | 符号定义与最小算术桥 | 核查每个公式符号首现就近释义、无单次孤立符号、无易看反换算式；反直觉数字/倍率跃迁须补齐“单位换算 + 分项加和” |
| **Tip 12** | 陈述语体、单向引用与补丁断舍离 | 清零标题与正文问号、设计章前向剧透；删去与主结论无关的支线数据点及其多层防御性免责补丁 |
| **Tip 13** | 默认交付 arXiv / 顶会双栏 LaTeX PDF 与书签大纲 | 默认以 `acmart` `sigconf` 双栏 LaTeX 源码（参照 `arXiv:2310.04158`）编译输出可投稿 PDF（含完整多级侧边栏书签大纲，用 `scripts/check_pdf_toc.py --tex main.tex --no-inline-toc` 校验）；仅单栏内部长文另附可点击内嵌目录 |
| **Tip 14** | 多维结论分层收束并拆除写作脚手架 | 面对“既要看懂总体趋势、又要多维考虑全面”的选型/建模论文，按“总体结论 + 2–4 条关键边界条件 + 附录对照表”组织；**严禁把“采用三层结构”“主航道”“换档开关”“细表沉附录”等元写作话术和生造比喻残留在正文或图内** |
| **Tip 15** | 画图强制联动 `$paper-figure-draw` | 所有论文插图的新建、重绘与体检一律调用 `$paper-figure-draw`，先从当前模板实测 `\textwidth` 与 `\columnwidth` 并用 `figcheck.py --tex-pt` 换算槽宽（`504/240 bp` 仅为 `acmart sigconf` 典型参考值），输出单页矢量 `.pdf` 直插 LaTeX，确保 `figcheck.py` 0 ERROR 与图注逐字同步 |
| **Tip 16** | 多厂商 AI 对抗与研发锚点显性留白 | 默认启用至少两家不同厂商顶级 AI（如 Google + OpenAI）独立对抗与盲审；研发迭代途中用显性留白框标出待补实验/待调研缺口，以双栏 PDF 作为用户与多 AI 协同演进的唯一锚点，终稿前清零全部留白 |
