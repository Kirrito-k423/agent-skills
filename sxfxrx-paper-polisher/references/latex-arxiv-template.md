# arXiv 与顶会双栏 LaTeX 论文排版规范（中英文通用）

本参考文档定义 `$sxfxrx-paper-polisher` 的**默认论文成稿格式**：可直接提交 arXiv 或计算机体系结构/系统顶会（ISCA/MICRO/HPCA/ASPLOS/SOSP/OSDI/MLSys）采纳的 **LaTeX 双栏排版与编译 PDF**，视觉版式默认参照 *Victima*（MICRO '23，`arXiv:2310.04158`，ACM `acmart` `sigconf` 双栏样式），并完整支持中文学术论文排版。

---

## 1. 格式选择与硬性原则

1. **默认一律输出双栏 LaTeX 源码与编译 PDF**：交付物必须包含可复现的 `.tex` 源码、参考文献（`.bib` 或规范 `thebibliography`）、由 `$paper-figure-draw` 产出的单页矢量 `.pdf` 图件以及编译后的双栏终版 `.pdf`。
2. **严禁默认退回单栏网页风导出**：不得把 Chrome Headless HTML 单栏长页当作默认学术论文交付物；仅当用户明确要求单栏内部技术长文或网页可读版时，才切换为单栏并附带内嵌目录。
3. **模板选择**：
   - **英文默认 arXiv / ACM 顶会版（同款 `arXiv:2310.04158`）**：`\documentclass[sigconf,nonacm,screen]{acmart}`（`nonacm` 去除未授权的 ACM 版权脚注与伪造会议眉脚；若投稿指定 ACM 会议则按官方 CFP 选项切换）。
   - **中文默认双栏 arXiv / 顶会版（强烈推荐，消除过小过密阅读压迫感）**：`\documentclass[sigplan,10pt,nonacm,screen]{acmart}`（ACM ASPLOS / SOSP / PLDI / EuroSys 标准 `10pt` 双栏样式）。相比 `sigconf`（为英文低 x-height 设计的 `9pt/10pt` 紧凑排版），`sigplan,10pt` 在**保持跨栏槽宽完全一致（`\textwidth=505.89pt ≈ 504 bp`，所有 `$paper-figure-draw` 跨栏图 1:1 兼容）**的前提下，将正文升至 `10pt`、栏距由 `18pt` 扩至 `24pt`，再配合 `Scale=0.95` 与 `14.0pt` 行距（约 `1.47×` 中文行高），让满格方块汉字读起来舒展清爽。
   - **IEEE 顶会版**：当用户明确指定 IEEE 会议（如 HPCA/SC/DAC）时，切换 `\documentclass[conference]{IEEEtran}` 或 `\documentclass[journal]{IEEEtran}`。
4. **编译引擎优先顺序**：
   - 首选 **`tectonic`**（内置 XeTeX 引擎，原生支持 UTF-8、`xeCJK` 与系统 TrueType/OpenType 中文字体，自动按需拉取宏包，且自动执行多遍编译收敛交叉引用与 PDF 书签）。
   - 次选 **`xelatex`**（搭配 `bibtex` 或 `biber`，至少编译两至三遍确保引用、页码与书签收敛）。
   - 英文纯 ASCII/Latin 论文若无 CJK 需求也可使用 `pdflatex`，但中文及中英混排论文**必须**使用 `tectonic` 或 `xelatex`。

---

## 2. 中文双栏 `acmart` 标准导言区骨架

中文双栏论文建议采用以下导言区（按操作系统自动匹配常规学术字体：正文宋体、章节标题与强调黑体、定理/引用楷体；数学公式与英文沿用 `acmart` 经典的 Libertine/NewTX 学术衬线体系）：

```latex
\documentclass[sigplan,10pt,nonacm,screen]{acmart}

% 1. 中文引擎与跨平台可移植字体配置（tectonic / xelatex；每个主/粗/楷/等宽字族独立检测；Scale=0.95 匹配 10pt 英文视觉字高）
\usepackage{xeCJK}
\IfFontExistsTF{Songti SC}{%
  \IfFontExistsTF{Songti SC Bold}{%
    \IfFontExistsTF{Kaiti SC}{%
      \setCJKmainfont[BoldFont={Songti SC Bold},ItalicFont={Kaiti SC},Scale=0.95]{Songti SC}%
    }{%
      \setCJKmainfont[BoldFont={Songti SC Bold},AutoFakeSlant=0.18,Scale=0.95]{Songti SC}%
    }%
  }{%
    \setCJKmainfont[AutoFakeBold=2.0,AutoFakeSlant=0.18,Scale=0.95]{Songti SC}%
  }%
}{%
  \IfFontExistsTF{Noto Serif CJK SC}{%
    \setCJKmainfont[AutoFakeBold=2.0,AutoFakeSlant=0.18,Scale=0.95]{Noto Serif CJK SC}%
  }{%
    \IfFontExistsTF{FandolSong}{%
      \setCJKmainfont[AutoFakeBold=2.0,Scale=0.95]{FandolSong}%
    }{%
      \PackageError{cjkfont}{未检测到可用的中文衬线字体（Songti SC / Noto Serif CJK SC / FandolSong）}{请安装 Noto CJK 或 TeX Live Fandol 中文字体包后重新编译。}%
    }%
  }%
}
\IfFontExistsTF{PingFang SC}{%
  \IfFontExistsTF{PingFang SC Semibold}{%
    \setCJKsansfont[BoldFont={PingFang SC Semibold},Scale=0.95]{PingFang SC}%
  }{%
    \setCJKsansfont[AutoFakeBold=2.0,Scale=0.95]{PingFang SC}%
  }%
  \setCJKmonofont[Scale=0.92]{PingFang SC}%
}{%
  \IfFontExistsTF{Noto Sans CJK SC}{%
    \setCJKsansfont[AutoFakeBold=2.0,Scale=0.95]{Noto Sans CJK SC}%
    \IfFontExistsTF{Noto Sans Mono CJK SC}{%
      \setCJKmonofont[Scale=0.92]{Noto Sans Mono CJK SC}%
    }{%
      \setCJKmonofont[Scale=0.92]{Noto Sans CJK SC}%
    }%
  }{%
    \IfFontExistsTF{FandolHei}{%
      \setCJKsansfont[Scale=0.95]{FandolHei}%
      \IfFontExistsTF{FandolFang}{\setCJKmonofont[Scale=0.92]{FandolFang}}{\setCJKmonofont[Scale=0.92]{FandolHei}}%
    }{%
      \PackageError{cjkfont}{未检测到可用的中文无衬线/等宽字体（PingFang SC / Noto Sans CJK SC / FandolHei）}{请安装对应中文字体包后重新编译。}%
    }%
  }%
}
\xeCJKsetup{
  CJKecglue={\hskip 0.22em plus 0.08em minus 0.04em},
  PunctStyle=quanjiao,
  AutoFakeBold=false
}

% 1.1 中文舒适行距与段距（严禁修改 \baselinestretch；通过 \g@addto@macro 设置各级 \baselineskip，完全兼容 acmart 校验）
\makeatletter
\g@addto@macro\normalsize{\setlength\baselineskip{14.0pt}}
\g@addto@macro\small{\setlength\baselineskip{12.8pt}}
\g@addto@macro\footnotesize{\setlength\baselineskip{11.6pt}}
\g@addto@macro\scriptsize{\setlength\baselineskip{10.5pt}}
\makeatother
\setlength{\parskip}{3.5pt plus 1.5pt minus 0.5pt}

% 2. 数学、表格、图形与双栏排版辅助
\usepackage{amsmath,amssymb,amsthm}
\usepackage{booktabs}
\usepackage{tabularx}
\usepackage{array}
\usepackage{multirow}
\usepackage{graphicx}
\usepackage{balance}
\usepackage{enumitem}

% 2.1 浮动体与题注“内紧外疏”间距规范（视觉邻近律：外距 >= 3.6x 内距）
% 避免 acmart 默认大题注间距叠加小浮动体间距，导致连续排布两张表/图时题注离相邻图表更近
\captionsetup{font={small}, skip=5pt}
\captionsetup[table]{position=top, font={small}, skip=5pt}
\captionsetup[figure]{position=bottom, font={small}, skip=5pt}
\setlength{\abovecaptionskip}{5pt}
\setlength{\belowcaptionskip}{0pt}
\setlength{\floatsep}{18pt plus 3pt minus 2pt}
\setlength{\dblfloatsep}{20pt plus 3pt minus 2pt}
\setlength{\textfloatsep}{13pt plus 2pt minus 2pt}
\setlength{\dbltextfloatsep}{14pt plus 2pt minus 2pt}

% 3. 中文本地化标签（不改英文模板双栏骨架）
\renewcommand{\abstractname}{摘\quad 要}
\renewcommand{\figurename}{图}
\renewcommand{\tablename}{表}
\renewcommand{\refname}{参考文献}
\renewcommand{\appendixname}{附录}

% 4. PDF 侧边栏多级书签与超链接配置（acmart 已加载 hyperref，用 \hypersetup 覆盖）
\hypersetup{
  bookmarks=true,
  bookmarksnumbered=true,
  bookmarksopen=true,
  bookmarksopenlevel=2,
  colorlinks=true,
  linkcolor=blue!55!black,
  citecolor=green!40!black,
  urlcolor=blue!55!black
}
```

### 字体与排版细节核查点

- **零乱码方块字（tofu）**：严禁依赖系统不存在的字体名；编译前先用 `fc-list :lang=zh family` 确认本机确切字体名。若文中出现带圈数字 `①②③④⑤` 或特殊符号（如 `×`、`–`、`≥`、`≤`、`≈`、`∞`），确保所选字体或回退字体包含对应字形，或改用标准 LaTeX 数学符号（`\times`、`\textendash`、`\ge`、`\le`、`\approx`、`\infty`、`\textcircled{\scriptsize 1}`）。
- **中文字号、行距与段间呼吸感**：英文 `sigconf` 的 `9pt/10pt`（`1.11×`）对满格汉字过于局促；中文双栏默认采用 `[sigplan,10pt,nonacm,screen]` + `Scale=0.95` + `\g@addto@macro\normalsize{\setlength\baselineskip{14.0pt}}`（约 `1.47×` 中文行高）+ `\parskip=3.5pt`。使用 `acmart` 时**严禁调用 `\linespread{...}` 或重定义 `\baselinestretch`**（`acmart` 会在 `\end{document}` 显式报错拦截），上述 `\g@addto@macro` 写法不触碰 `\baselinestretch` 且完全合规。
- **长路径与代码标识符断行**：正文或附录中的长文件路径与带下划线文件名（如 `data/paper_tensor_value_breakdown.csv`）应使用 `\nolinkurl{...}` 替代 `\texttt{...}`，防止双栏窄宽下触发 `Overfull \hbox`。
- **逻辑断行（Tip 7）**：中文主标题按语义停顿（如全角冒号 `：` 后）用 `\\` 主动换行，绝不在固定词组中间断开；英文副标题可用 `\subtitle{...}` 紧随其后。

---

## 3. 作者、单位、邮箱与协作 AI 署名规范（分三类交付版本）

**严格区分研发协作与正式投稿规范**：arXiv 官方政策与 ACM/IEEE 顶会规范均**禁止将生成式 AI 列为正式论文作者**。因此本规范清晰分离三种交付形态：**研发协作版**与**正式 arXiv 预印本版**通过编译开关 `\newif\ifarxivstrict` 一键切换，**顶会正式投稿版**按当届会议 CFP 独立配置匿名、模板与披露要求，既满足研发期直观展示人类与多 AI 协作贡献，又确保正式投稿零违规：

| 交付形态 | 适用场景 | 作者字段（`\author`）写法 | AI 协作信息呈现位置 |
|---|---|---|---|
| **研发协作 / 内部交流版**（`\arxivstrictfalse`） | AI 研发锚点迭代、团队评审，或用户明确要求展示人类+AI 联名署名 | 人类作者（姓名、邮箱、单位）+ 参与 AI 模型与所属公司，并通过 `\authornote` 明确人类通信作者责任与 AI 分工 | 首页作者区 + 首页分工脚注 |
| **正式 arXiv 预印本版**（`\arxivstricttrue`） | 上传 arXiv 公开预印本 | **仅列人类作者**（姓名、邮箱、单位） | 首页 `\thanks` 披露脚注及文末「AI 协作与致谢」节 |
| **顶会正式投稿版** | 向 ISCA / MICRO / HPCA / ASPLOS / SOSP / MLSys 投稿 | 严格遵照当届会议 CFP（双盲匿名 `anonymous`、官方模板选项与语种要求） | 按当届 CFP 的 AI 使用披露政策填写 |

标准可切换写法示例：

```latex
\newif\ifarxivstrict
\arxivstrictfalse % 正式提交 arXiv 时切换为 \arxivstricttrue

\ifarxivstrict
  % 正式 arXiv 投稿：仅列人类作者；用 \authornote 披露 AI 协作（避免 acmart 在 \thanks 后自动追加英文句点）
  \author{Shaojie Tan}
  \authornote{通信作者，负责研究问题定义、核心设计与全流程把关。AI 协作声明：本文在起草、数学核验、图件绘制与独立盲审环节协作使用了 Gemini Neon（Google）、GPT-6.3 Astra（OpenAI）与 MiniMax M4（MiniMax），所有论断、数据与结论均由人类作者核验并承担全部学术责任。}
  \email{943648187@qq.com}
  \affiliation{%
    \institution{华为技术有限公司}
    \country{中国}
  }
  \renewcommand{\shortauthors}{Shaojie Tan}
\else
  % 研发协作版：直观展示实际参与本工作的 AI 模型与所属公司
  \author{Shaojie Tan}
  \authornote{通信作者，负责研究问题定义、核心设计与全流程把关。}
  \email{943648187@qq.com}
  \affiliation{%
    \institution{华为技术有限公司}
    \country{中国}
  }
  \author{Gemini Neon}
  \authornote{协作 AI 模型，共同参与起草、推导、图件对抗绘制与跨厂商独立盲审。}
  \affiliation{\institution{Google}\country{}}
  \author{GPT-6.3 Astra}
  \authornotemark[2]
  \affiliation{\institution{OpenAI}\country{}}
  \renewcommand{\shortauthors}{Shaojie Tan, Gemini Neon, GPT-6.3 Astra}
\fi
```

- **实事求是原则**：只记录真实参与了本论文工作的 AI 模型可读名称与所属公司，绝不编造未调用的模型。
- **版面清洁**：用 `\renewcommand{\authorsaddresses}{}` 去除冗余通讯地址页脚，并在 `\shortauthors` 中设置紧凑页眉作者串以防溢出。

---

## 4. 研发迭代留白宏（起草 / 留白 / 迭代交互模式）

当本 Skill 用作 AI 研发循环的核心锚点时，在导言区统一定义**双参数显性留白宏 `\openGap{类型}{具体事项}`**（不引入未定义的 `\todo`）。迭代阶段开启 `\draftgapstrue`，所有待补实验、待调研基线与待绘图件以醒目浅橙框呈现在双栏 PDF 对应位置；切至终稿投稿模式（`\draftgapsfalse`）时，**任何残留 `\openGap` 调用都会直接触发编译报错**，彻底杜绝“只关开关、漏删留白”的隐患：

```latex
\usepackage{xcolor}
\newif\ifdraftgaps
\draftgapstrue % 研发迭代阶段开启；终稿投稿前切为 \draftgapsfalse 并清空所有留白调用
\newcommand{\openGap}[2]{%
  \ifdraftgaps
    \par\noindent\fcolorbox{orange!75!black}{orange!8!white}{%
      \parbox{\dimexpr\linewidth-2\fboxsep-2\fboxrule\relax}{%
        \footnotesize\textbf{[待补#1]} #2%
      }%
    }\par\vspace{3pt}%
  \else
    \PackageError{openGap}{终稿模式检测到未清零留白：[待补#1] #2}{请补齐对应内容并删除该 \string\openGap\space 调用后再编译终稿。}%
  \fi
}
% 用法示例：\openGap{实验}{在 256 卡真实集群补测 DS-V4.1F 1M 队列停顿，替换当前同源仿真点。}
% 用法示例：\openGap{调研}{核对 2026 年 CXL 3.1 交换芯片量产报价，补入表 3 物料清单。}
```

### 4.1 长期研发锚点双账本编译开关（`\ifanchorledger`）

在研发锚点模式下，文末附录默认输出「全周期实验演进总账表」「相对基线 `1.0×` 跨阶段性能演进图」与「PDF 语义化版本演进日志表」（完整字段、分类与版本号规则见 [长期研发锚点双账本与性能演进规范](living-anchor-ledger.md)）。导言区同步定义独立开关：

```latex
\newif\ifanchorledger
\anchorledgertrue % 研发锚点版默认开启；正式双盲投稿若 CFP 禁止过程记录，可切换为 \anchorledgerfalse
```

---

## 5. 图表接入与双栏防溢出规范

### 5.1 接入 `$paper-figure-draw` 矢量图件

- **按当前模板实测槽宽换算**：先在 LaTeX 编译日志中读取当前模板的实际 `\the\textwidth` 与 `\the\columnwidth`（`acmart` `sigconf` 典型参考值约为跨栏 `506 TeX pt ≈ 504 bp`、单栏 `241 TeX pt ≈ 240 bp`；切换 `IEEEtran` 或其他会议模板时务必重测），调用 `paper-figure-draw/scripts/figcheck.py` 时传入 `--tex-pt <实测 TeX pt>` 由脚本自动按 $W_{\mathrm{bp}} = W_{\mathrm{TeX\,pt}} \times \frac{72}{72.27}$ 换算，确保 1:1 印刷字号零失真。
- **直接引用矢量 PDF**：跨栏图（`figure*`）用 `\includegraphics[width=\textwidth]{...final.pdf}`，单栏图（`figure`）用 `\includegraphics[width=\columnwidth]{...final.pdf}`，优先嵌入内嵌 TrueType 字体的单页矢量 `final.pdf`，绝不把低分辨率 PNG 当作终版插图。
- **图文与图注同步**：`\caption{...}` 必须与对应图件目录中的 `final.caption.txt` 核心事实、编号与术语完全一致，并使用 `\label{fig:...}` + `图~\ref{fig:...}` 自动编号引用，杜绝手工错号。

### 5.2 双栏表格规范（`booktabs` 三线表，杜绝 7pt 密压表）

- 2–3 列精简表（如核心符号表）放单栏 `table` 环境，使用 `tabularx{\columnwidth}`；在 `[sigplan,10pt]` 下使用 `\footnotesize`（`8pt/11.6pt` 行距），尽量避免退化至难辨笔画的 7pt `\scriptsize`。
- 4 列以上宽表（如显存账本、硬件配置、模型谱系、部署配置、TCO 清单）放跨栏 `table*` 环境，使用 `tabularx{\textwidth}` + `booktabs`（`\toprule`/`\midrule`/`\bottomrule`）+ `\renewcommand{\arraystretch}{1.24}`：常规 3–5 列表优先 `\small`（`9pt/12.8pt`），6–7 列密集表用 `\footnotesize`（`8pt/11.6pt`）配合 `\setlength{\tabcolsep}{3.2–4pt}` 确保**既舒展清晰又零向右溢出页边**。
- 所有表格注脚与参考文献表在 `[sigplan,10pt]` 下统一使用 `\footnotesize`（`8pt/11.6pt`），表格注脚置于 `\bottomrule` 下方，避免单元格内塞入超长整段文字。

### 5.3 长公式与定理环境

- 双栏单栏宽度较窄（约 8.5 cm），超过单栏宽度的公式**必须**拆行（`align` / `multline`）或放入双栏跨栏公式块，严禁公式冲入右侧栏或页边。
- 定理（如附录定理 A.1–A.4）使用标准 `amsthm` 环境或浅灰细框 `framed`/简约学术样式，保持顶会克制审美，不使用花哨网页彩色大卡片。

---

## 6. 编译验收与双层检查硬门禁

编译完成双栏 PDF 后，必须依次通过以下四项实测验证，缺一不可：

1. **编译日志清零致命告警与可移植复现**：构建脚本必须在 LaTeX 引擎返回非零退出码（含终稿 `\openGap` 触发的 `\PackageError`）时立即中止交付；检查编译日志中的 `Undefined control sequence`、`Undefined reference`、`Citation ... undefined`、`Missing character`（中文缺字！）以及严重的 `Overfull \hbox`（> 6pt 必须定位并修复）；交付投稿源码包前，确保所有相对路径图件齐全且所有主/附属中文字体均具备独立存在性检测与回退，并验证从源码干净重编译成功。
2. **PDF 侧边栏书签大纲校验**：运行本 Skill 自带脚本校验多级侧边栏书签完整无缺漏且页码单调递增（双栏 arXiv/会议版按惯例不插正文目录页，传 `--no-inline-toc`）：
   ```bash
   uv run --no-project --with pymupdf python3 scripts/check_pdf_toc.py paper.pdf --tex main.tex --no-inline-toc
   ```
3. **逐页视觉体检**：将生成的 PDF 按页渲染为 PNG（`pdftoppm -png -r 150` 或 PyMuPDF），**实际查看首页、含跨栏图页、含宽表页、含定理公式页及参考文献末页**，确认：
   - 标题/作者/单位/邮箱块居中对齐且无异常断行；
   - 全部中文字体、符号与数学公式清晰无方块字；
   - 无表格/公式越界、无图文重叠、无大面积诡异空白页、无孤寡标题；
   - **题注邻近归属清晰（内紧外疏）与阅读呼吸感**：检查正文行距、宽表字号与连续排布的图/表页（如两张连续表或图+表同页），确认中文正文达 `10pt / 13.8–14.2pt` 舒展行距、无大面积 7pt 密压表格，且每张图/表的题注紧贴自身内容（≤ 5 pt）、与相邻浮动体间距明显大于题注内距（≥ 3.6×，如 18–20 pt），绝不出现“表 B 标题看起来更贴近表 A 底部”的视觉错位；
   - 末页双栏通过 `\balance`（或合理分页）基本均衡。
4. **跨厂商异构 AI 终审签收**：将编译后的 PDF 页面图像、`.tex` 源码与原始 Markdown/数据摘要交给另一家顶级厂商 AI 执行独立视觉与事实抽查（详见 [多厂商顶级 AI 对抗协议](multi-vendor-adversarial.md)）。
