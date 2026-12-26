# 顶会范例拆解：Victima（MICRO 2023）对照 SAFARI 写作规范

本参考文档基于 SAFARI Research Group 发表在 MICRO 2023 的论文 *Victima: Drastically Increasing Address Translation Reach by Leveraging Underutilized Cache Resources*（DOI `10.1145/3613424.3614276`，核验版本 `arXiv:2310.04158v3`），逐章拆解 SAFARI《Writing Resources/good paper》的真实落地方式，并总结从该文实证发现的“逐字挑刺”警示案例。

---

## 一、正例拆解：SAFARI 写作算法的逐章执行

### 1. Abstract（第 1 页）：三段走完六步，信息密度极高

- **第一段（问题 + 重要性 + 两类旧方案短板）**：开篇第一句直接定调 `Address translation is a performance bottleneck in data-intensive workloads due to large datasets and irregular access patterns...`；随后用 `(i) large hardware TLBs or (ii) large software-managed TLBs` 归类前人方案，并紧接 `Unfortunately, both solutions have significant drawbacks: ...` 一次对比两类代价。
- **第二段（方案 + 核心思想 + 两组件机制）**：显性亮出 `We present Victima...` 与 `The key idea of Victima is to repurpose L2 cache blocks to store clusters of TLB entries...`；接着严格采用方法论计数分组 `Victima has two main components. First, a PTW cost predictor (PTW-CP)... Second, a TLB-aware cache replacement policy...`。
- **第三段（量化结果 + 上限参照 + 五项特性 + 开源）**：
  - 用括号紧凑并行汇报双环境数据：`in native (virtualized) execution environments Victima improves average end-to-end application performance by 7.4% (28.7%) over ... and by 6.2% (20.1%) over ...`。
  - 给出**乐观上限参照**（`similar performance as an optimistic 128K-entry L2 TLB, while avoiding the associated area and power overheads`），让读者瞬间理解 7.4% 的含金量。
  - 末尾列出兼容性、透明性及低开销（0.04% 面积、0.08% 功耗）并附源码链接。

### 2. Introduction（第 1–2 页）：摘要的完全映射扩展 + 显性路标

- **加粗段首词显性化论证**：依次用 `Drawback of Large Hardware TLBs.`、`Drawbacks of Large Software-Managed TLBs.`、`Opportunity: Leveraging the Cache Hierarchy.`、`Key Mechanism.`、`Key Results.` 将整篇引言切成一眼可扫读的逻辑模块。
- **方法论计数 + 前向指针**：每类短板均按 `First, ... Second, ... Third, ...` 编号展开，并在段尾指向后续定量分析节（`Section 3.1/3.2 provides a detailed quantitative analysis...`）。
- **正面预判隐患**：在 `Opportunity` 段中主动点破读者第一反应（`One potential pitfall of this approach is the potential reduction of caching capacity... However, as we show in §3...`），再用事实回击，干净利落。
- **清晰目标与四条结果**：单列 `Our goal in this work is...` 与 `(i)–(iv)` 四项设计约束；`Key Results.` 明确报数 `Our evaluation yields four major results... First, ... Second, ... Third, ... Fourth, ...`；最后以 `This paper makes the following major contributions:` 给出 4 条简洁贡献。

### 3. Background & Motivation（第 3–6 页）：零基础铺垫 + 末尾重申目标

- **手把手图解背景（§2）**：对虚存抽象、四级页表、虚拟化嵌套分页、MMU 逐节建底。Fig. 1（四级页表遍历）、Fig. 2（原生 MMU）、Fig. 3（虚拟化 MMU）均在图中使用圆圈序号 ①–⑤，正文句子同步嵌入对应圆圈编号，彻底践行“hold their hand”。
- **定量拆穿旧方案 + 量化验证机会（§3.1–§3.4）**：
  - 先报总体瓶颈数据（39 MPKI、137 cycles 平均 PTW、占 30% 执行周期，Fig. 4）。
  - §3.1 用乐观延迟（Fig. 6）与 CACTI 真实延迟（Fig. 7）对照，直观说明硬件 TLB 扩容被访问延迟抵消；再补测 L3 TLB（Fig. 8）。
  - §3.2 明确报出 `four key disadvantages`（First/Second/Third/Fourth），用 Fig. 9 定量印证 STLB 在原生场景几乎无延迟优势。
  - §3.3 用理想缓存命中上限（Fig. 10：LLC 命中也能降 71.9% 延迟）证明路线潜力；§3.4 用 L2 块复用分布（Fig. 11：92% 零复用）打消缓存容量竞争顾虑。
- **严格收尾（§3.5 Our Goal）**：单独设立 `3.5 Our Goal`，完整重申目标、四条工程约束与核心思想——完美对应 SafariWiki 的“Motivation 末尾必须重申目标”。

### 4. Design Overview & Detailed Design（第 6–10 页）：先总后分 + 路线图 + 平行对称

- **先总后分（§4）**：整章只做高层设计，配 Fig. 12 上下对照图（上：Baseline 驱逐丢弃走高延迟 PTW；下：Victima 经预测写入 L2 缓存直接命中），同样配 ①–⑨ 序号联动正文。
- **显性路线图（§5 首句）**：`We describe in detail (i) how the L2 cache is modified..., (ii) how Victima inserts..., (iii) how address translation flow changes..., (iv) how Victima operates in virtualized environments and (v) how Victima maintains TLB entries coherent.`
- **严丝合缝的平行结构（Rule 7）**：
  - §5.2 中 `Inserting a TLB Block into the L2 Cache upon an L2 TLB Miss` 与 `upon an L2 TLB Eviction` 使用完全一致的 4 步结构与相同图编号 ①–④。
  - §5.4 虚拟化版本继续镜像复用完全相同的两段结构（`upon a Nested TLB Miss` / `upon a Nested TLB Eviction`）。
  - §6.1（上下文切换）与 §6.2（TLB Shootdown）各用 `(i)` / `(ii)` 平行拆解两类失效操作。
- **讲清设计演化推导（§5.2 特征选择）**：从 10 特征表（Table 1）→ 三种 MLP 与比较器对比表（Table 2）→ 决策边界可视化（Fig. 16），让读者看到 24 字节 4 比较器并非拍脑袋，而是由数据边界自然推导得出。

### 5. Evaluation Results（第 12–13 页）：五步法与 GMEAN 落地

- **标准五步法示例（§9.1 Fig. 20–22）**：
  - 解释图：`Figure 20 shows the execution time speedup provided by ... compared to Radix.`
  - 报数并降序观察：`We make two key observations: First, Victima on average respectively outperforms ... Second, Victima achieves similar performance gains as Opt.L2-TLB 128K without ...`
  - 顺势追问成因并引出分解图：`To better understand the performance benefits achieved by Victima, we examine the impact of Victima on (i) the number of PTWs and (ii) the L2 TLB miss latency.`
  - 逐图观察 + 末句总结论：`We conclude that Victima delivers significant performance gains compared to all evaluated systems due to the reduction in the number of PTWs which in turn leads to a reduction in the total L2 TLB miss latency.`
- **评测图规范（Tip 1）**：Motivation 与 Evaluation 全部多负载柱状图（Figs. 5–11、20–29）均在最右侧统一放置 `GMEAN` 平均项，图例、坐标轴标签与归一化口径清晰。

### 6. Related Work（第 13–14 页）：逐字复现 SafariWiki 模板

- **三步开篇几乎一字不差**：
  1. `To our knowledge, Victima is the first software-transparent mechanism that proposes caching TLB entries in the cache hierarchy to increase the translation reach of the processor.`
  2. `We have already comprehensively compared Victima to (i) ... and (ii) ... in §9.1 and §9.3.`
  3. `In this section, we qualitatively compare Victima to other related prior works that propose solutions to reduce address translation overheads.`
- **七类主题成组对比**：通过 7 个加粗小主题（`Storing TLB Entries in On-chip Resources`、`Efficient TLBs and Page Walk Caches`、`Alternative Page Table Designs` 等），每段先引用整组文献总结路线，再用 `In contrast, ...` / `Victima is complementary/orthogonal to ...` 整组对比；仅对最接近的 2 篇 GPU 缓存 TLB 前作（`[103, 104]`）做了具体机制区分与补充定量说明（仅差 0.8%）。

---

## 二、可复用的高质量学术短语库（Tip 6 & Tip 9）

润色英文论文时，优先稳定复用以下清晰、克制、主语明确的高频句式（而非为求“换词”引入生僻或含糊表达）：

| 语义功能 | Victima 中反复复用的好短语 |
|---|---|
| 引出目标与方案 | `Our goal in this work is to ...` / `To this end, we present [Name], a ...` |
| 显性点出核心思想 | `The key idea of [Name] is to ..., thereby ...` / `Doing so provides ...` |
| 过渡到机制解释 | `This way, if ..., [Name] can directly ...` / `We describe in detail (i) ..., (ii) ..., and (iii) ...` |
| 引出实验动机 | `To better understand [X], we conduct a study where ...` / `To validate our claim, Figure X shows ...` |
| 汇报观察与因果 | `We make N key observations. First, ...` / `We observe that ...` / `This is because ...` / `This can be attributed to the fact that ...` |
| 收束阶段结论 | `We conclude that ...` |
| 显性对比差异（Tip 9） | `In contrast, ...` / `In contrast to these works, [Name] ...` / `Unlike [X], [Name] does not require ...`（全篇不使用 `on the other hand` 代替对比） |
| 界定与相关工作关系 | `[Name] is complementary to these techniques as ...` / `[Name] is orthogonal to these techniques and can operate with ...` |

---

## 三、实证挑刺警示：为什么“零基础逐字检查”（Tip 8）不可或缺

即便在 *Victima* 这篇由 SAFARI 组亲自打磨的 MICRO 顶会论文（`arXiv:2310.04158v3`）中，如果用 Tip 2 / Tip 5 / Tip 8 做一遍“零基础挑刺”，依然能抓到以下真实瑕疵。这些真实样本直接说明了**润色第五层与机械挑刺脚本的价值**：

| 涉及规则 | Victima（arXiv v3）中的真实样本 | 润色与定稿时应如何防堵 |
|---|---|---|
| **Tip 5（图文命名一致）** | 正文通篇称 `PTW cost predictor (PTW-CP)`，但 Fig. 12、14、15、18 的图内框及 §7 正文写成了 `PTW Cost Estimator` | 定稿前建立核心术语表，交叉核对正文、图内标签、表头和伪代码，杜绝“正文 Predictor、图里 Estimator” |
| **Rule 8 / Tip 8（编号检查）** | Abstract 末尾列表出现重复编号 `(iv) is compatible with ... and (iv) incurs ...`；§8 模拟器扩展列表从 `(iv)` 直接跳到 `(vi)`，漏了 `(v)` | 逐段检查所有 `(i)/(ii)/(iii)` 与 `First/Second/Third` 编号连续性与报数一致性 |
| **Tip 8（图引与拼写核查）** | §5.4 `Address Translation Flow` 正文误写 `Figure 18 shows the address translation flow...`（实际对应下方 `Figure 19`）；拼写与语法笔误如 `adddresses`（§5）、`Maintainance`（§6 标题）、`betweeen`（§3.2）、`conlude`（§9.2.4）、`occurence`（§11）、`is performs`（§5.4）、Fig. 4 纵轴 `Ocurrences` | 使用 `\ref{}` 防止手工写错图号，并对正文与图内文字做独立拼写和语法体检 |
| **Rule 5 / Tip 4（时态统一）** | §1 第 2 段用完成时 `Previous works have proposed`，而 §3 与 §10 用一般现在时 `Previous works propose` | 统一改为一般现在时 `Previous works propose`，保持全篇时态一致 |
| **Tip 1（图表细节说明）** | Fig. 4 的 x 轴截断说明放在脚注、Fig. 11 的 y 轴从 75% 起步提示放在正文括号中；若同步写入图注，自解释性更强 | 将截断坐标、归一化基准与均值口径直接写进图注，并确保 `GMEAN/AVG` 视觉加粗 |
| **Tip 2（参考文献规范）** | 标题异常大小写（`[10] ImplicatiOns`、`[17] RethInking`、`[22] OrganizAtions`、`[148] TranslatiOn`、`[155] FIne-graIned`）；作者重复（`[96] Mohan Kumar Kumar`）；会议名混用（`[103] In MICRO 2021, 2021` vs `In MICRO, 2021`，`[34] MICRO, 2022` 缺少 `In`） | 用脚本与人工核对 `.bib`：统一会议缩写模板、检查异常词中大写与作者姓名拼写 |
