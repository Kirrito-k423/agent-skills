# 视觉版式与数据契约（对齐 `huawei-html-ppt`）

本 Skill 严格沿用 `huawei-html-ppt` 的华为浅色 16:9 汇报体系，在此基础上增加 `work_report_meta` 汇报语义契约与数据驱动双端（HTML + 原生 PPTX）渲染支持。

## 1. 视觉规范硬约束（承接 `huawei-html-ppt`）

- **画布尺寸**：1280×720 逻辑像素（对应 16:9 宽屏，合成模板时自动对齐模板 EMU 尺寸）。
- **页面结构顺序**：
  1. 独立封面（优先通过 OPC 原生复用 `huawei-light-16-9.pptx` 模板第 1 页，填入标题、确认作者、版本日期及已提供部门，移除空字段）；
  2. 章节目录页（有多个一级章节时默认在每章前重复完整目录，当前章深红 `#C00000` 加粗，已讲章节 `#AAAAAA` 变灰，后续章节 `#333333` 深灰，页码包含封面与各次目录）；
  3. 正文页固定顶置骨架：
     - 右上角极简浅灰章节定位文字（严禁堆放彩色胶囊标签或装饰贴纸）；
     - 红色加粗主标题（`#C00000`，单行直白说明本页议题，不强凑长判断句）；
     - 红色顶部分隔线；
     - **红底白字正方形“分析 / 结论”标签**（两行各两字居中，边长等于右侧浅灰结论区高度）+ **右侧 `#F2F4F6` 通栏浅灰结论块**（1–2 行直接亮出本页核心结论与适用边界）；
     - 下方细灰线 `#AEB8C0` 骑线围栏区（根据本页内容选左右双栏 `insight-system` / `insight-evidence` 或全宽通栏 `insight-mechanism` / `insight-zoom`，通过 `panel_widths` 灵活调栏宽，杜绝大块无意义留白）；
     - 页脚：`XX / YY  Huawei Confidential` + 华为 Logo（总页数计入模板 Thanks 结束页）；
  4. 结束页（原生复用模板第 5 页 Thanks）。
- **配色克制原则**：
  - 主色：深红 `#C00000`（标题、结论标签、关键困难/转折点、核心收益高亮）、炭黑 `#1D1D1A`（正文）、次要灰 `#666666`、表头/底托 `#F2F4F6`、框线 `#AEB8C0`。
  - 图形分组填充仅用少量低饱和底色区分层次：浅蓝 `#EDF2F6`、浅绿 `#E8F3EC`、浅灰 `#F3F3F3`、淡红警示 `#F8EDEC`（仅用于瓶颈、困难或红线警示）。**图内文字坚持黑/灰/红体系**，禁止彩虹文字、渐变和阴影。
- **可读性与矢量图质量**：
  - 中文字体统一 `Microsoft YaHei`（代码/标识符 `Consolas`），正文 ≥ 13 pt（HTML 15–18 px），表格 ≥ 10.5–12 pt，图中文字清晰不重叠；
  - 矢量图连线优先水平/垂直正交折线，接入节点端口边缘，**严禁连线穿字、节点压框或标签重叠**；复用 `huawei-html-ppt` 的 `Diagram.frame()` 时注意其默认分组标题字号为 `18 px`，窄分栏或长分组标题建议手绘 `rect` + 较小字号（`13–14 px`）防标题溢框；
  - 尽量减少无意义留白，同时保留合理边距与表后说明间距（≥ 12 px）。

## 2. `request.json` 统一数据结构

`request.json` 完全兼容 `huawei-html-ppt/scripts/ppt.py render`，并补充 `deck.work_report_meta`、`deck.agenda_summaries` 与 `deck.table_highlights`：

```json
{
  "text": "将本次 AI 复杂任务整理为面向用户的自注释工作汇报 PPT",
  "style": "insight-analysis",
  "purpose": "understand",
  "content_kind": "mechanism",
  "include_frontmatter": true,
  "frontmatter": {
    "title": "汇报主标题（可用 \\n 换行）",
    "subtitle": "一句话说明汇报范围与交付主题",
    "date": "2026-12-22",
    "repeat_agenda": true,
    "chapters": [
      { "title": "情境定位与任务拆解", "start_content": 1, "end_content": 2 },
      { "title": "核心设计与工作流机制", "start_content": 3, "end_content": 4 },
      { "title": "困难决策与实证验收", "start_content": 5, "end_content": 6 },
      { "title": "DFX 完备性与全景时间线", "start_content": 7, "end_content": 8 }
    ]
  },
  "deck": {
    "title": "输出文件基名（不含路径分隔符）",
    "style": "insight-analysis",
    "chapter": "右上角主题眉标",
    "agenda_summaries": {
      "1": "明确原始痛点与约束，把复杂工作拆为 4 个可验收阶段",
      "2": "拆解核心架构与渲染链路，确保外行看懂、专家可评审",
      "3": "还原关键卡点取舍与真实测试证据，交代未覆盖边界",
      "4": "盘点主线之外的 DFX 质量设计，并用全景时间线收官复盘"
    },
    "table_highlights": {
      "5": ["最终采用方案 B", "全部 6 项测试通过"],
      "7": ["已落地", "0 阻断项"]
    },
    "work_report_meta": {
      "task_name": "任务名称",
      "audience": "技术主管与跨领域评审读者",
      "execution_decoupled": true,
      "reporter_role": "独立复盘汇报子代理",
      "author": "谭邵杰 t00906153",
      "date": "2026-12-22",
      "star_coverage": {
        "situation_slides": [1],
        "task_slides": [2],
        "action_design_slides": [3, 4],
        "action_decision_slides": [5],
        "result_slides": [6],
        "dfx_slides": [7],
        "timeline_slides": [8]
      },
      "phases": [
        {
          "chapter_index": 1,
          "chapter_title": "情境定位与任务拆解",
          "stage_goal": "澄清痛点并冻结 4 阶段骨架",
          "difficulty": "需同时避免黑盒省略与琐碎流水账",
          "milestone": "完成规范契约与页序蓝图定稿"
        }
      ],
      "dfx_dimensions": [
        { "dimension": "全面性（Completeness）", "status": "已落地", "summary": "覆盖 HTML/PPTX/缺依赖降级路径" },
        { "dimension": "易用性（Usability）", "status": "已落地", "summary": "单条命令完成校验、渲染与转图" },
        { "dimension": "可扩展性（Extensibility）", "status": "已落地", "summary": "数据驱动高亮与章节导读，零硬编码" }
      ],
      "glossary": [
        { "term": "STAR", "plain_zh": "按情境-任务-行动-结果四步结构化汇报的方法" },
        { "term": "DFX", "plain_zh": "主功能之外的全面性、易用性、可扩展性、可靠性等质量设计" }
      ],
      "evidence_sources": [
        { "id": "E1", "type": "file", "ref": "SKILL.md 与脚本源码", "verified": true },
        { "id": "E2", "type": "command_output", "ref": "单元测试与 quick_validate 输出", "verified": true }
      ]
    },
    "slides": [ ]
  }
}
```

### 字段说明与索引约定
- `start_content` / `end_content`、`star_coverage.*_slides`、`table_highlights` 的键**一律采用从 1 开始的正文页序号**（不含封面与自动插入的目录页），避免作者手工换算插入目录后的偏移页码。
- `slides[]` 中每页支持 `huawei-html-ppt` 的全部标准块：`diagram`（矢量图，自动同源生成 SVG + `.drawio` + PPTX 原生形状）、`table`、`bullets`、`text`、`heading`、`chart`、`image`。
- **术语自注释落地**：除了在 `work_report_meta.glossary` 登记术语词表外，每页的 `panels` 中遇到这些术语首次出现时，须在正文/表格或底部说明行（`class: "note"`）中以大白话释义，确保直接读幻灯片即可理解。
- **演讲者备注（`notes`）**：用于存放证据来源编号、命令回溯路径、详细背景，不污染正文版面，同步写入 PPTX 演讲者备注与 HTML 隐藏 JSON。

## 3. 自动门禁检查项（`build_work_report.py validate`）

校验脚本按以下硬门禁与告警项自动体检：
1. **阻断项（任一失败则拒绝渲染）**：
   - `deck.style` 须为 `insight-analysis`（或 `technical-project` 且每正文页 `header_mode: "conclusion"`）；
   - `work_report_meta` 完整且 `star_coverage` 全部 7 个槽位非空、索引均指向有效正文页；
   - `action_design_slides` 每页至少包含 1 个可视化块（`diagram` / `image` / `chart`），杜绝核心设计无图纯字；
   - `timeline_slides` 每页至少包含 1 个可视化时间线（`diagram` / `image`）；
   - `work_report_meta.phases` 必须与 `frontmatter.chapters` 数量一致、`chapter_title` 逐项一致，且每阶段均填写 `stage_goal`、`difficulty`、`milestone`；
   - `dfx_dimensions` 至少包含 3 个不重复维度，且 `status` 属于 `已落地` / `部分落地` / `预留扩展` / `未覆盖`；
   - `glossary` 非空，每条均提供中文通俗解释；
   - `evidence_sources` 非空，每条须指明类型与可核查引用；
   - 所有正文页通过 `huawei-html-ppt/scripts/ppt.py validate` 全部结构与图元校验。
2. **质量告警（打印清单供作者复核）**：
   - 正文出现常见未解释英文缩写（在正文中出现但未在 `glossary` 登记且旁侧无括号中文注）；
   - 正文出现典型防御性空话（如“仅供参考”“仅做初步尝试”“由于时间有限”）；
   - 单页表格行数 > 6 行或标题长度 > 34 字（易折行拥挤）；
   - `execution_decoupled` 为 `false` 时提示建议由独立汇报子代理整理。

## 4. 视觉验收清查表（人工/多模态必查）

导出 PNG 后逐页检查以下 7 项，全部通过方可交付：
1. 封面背景图、标题、作者、日期完整清晰，无空字段残留；
2. 每章目录的当前红色高亮、已讲灰色与页码范围和实际页完全一致；
3. 顶部红标题单行或紧凑两行，“分析 / 结论”红方标居中对齐、结论块无截断溢出；
4. 所有逻辑图、架构图、时间线图无文字压线、无节点叠框、无标签出界；
5. 表格列宽合理、无中文单字竖排、无英文异常断词、关键红字高亮双端一致；
6. 每页术语具备自注释，领域小白无需查资料即可理解本页意思；
7. 末页模板 Thanks 完整，所有页脚 `XX / YY` 总页数包含 Thanks 页。
