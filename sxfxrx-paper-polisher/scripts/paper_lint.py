#!/usr/bin/env python3
"""SAFARI 论文机械挑刺与格式初筛脚本（仅依赖 Python 标准库）。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Sequence

ROMAN_TO_INT = {
    "i": 1,
    "ii": 2,
    "iii": 3,
    "iv": 4,
    "v": 5,
    "vi": 6,
    "vii": 7,
    "viii": 8,
    "ix": 9,
    "x": 10,
}

ALL_RULES = (
    "laundry-list",
    "on-the-other-hand",
    "filler-words",
    "long-sentence",
    "passive-voice",
    "past-tense",
    "roman-sequence",
    "duplicate-word",
    "term-consistency",
    "bib-format",
    "academic-question-mark",
    "design-forward-ref",
    "math-symbol-definition",
    "jargon-and-code-leak",
    "audit-patch-and-paren-bloat",
    "figure-seq-and-captions",
)

EN_LAUNDRY_RE = re.compile(
    r"(?:^|[.!?]\s+)(Also|In addition|Moreover|Furthermore|Besides)\s*,",
    re.MULTILINE,
)

ZH_LAUNDRY_RE = re.compile(
    r"(?:^|[。！？；\n]\s*)(此外|另外|而且|并且|同时)[，,]?"
)

EN_FILLERS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bmore recently\b", re.IGNORECASE), "精简为 recently 或直接说明具体时间/方法"),
    (re.compile(r"\bin order to\b", re.IGNORECASE), "精简为 to"),
    (re.compile(r"\bdue to the fact that\b", re.IGNORECASE), "精简为 because"),
    (re.compile(r"\bit is worth noting that\b", re.IGNORECASE), "直接陈述要点，删去空洞铺垫"),
    (re.compile(r"\bit should be noted that\b", re.IGNORECASE), "直接陈述要点，删去空洞铺垫"),
    (re.compile(r"\bas a matter of fact\b", re.IGNORECASE), "删除无信息填充语"),
    (re.compile(r"\ba large number of\b", re.IGNORECASE), "精简为 many 或给出具体数量"),
    (re.compile(r"\bbasically\b", re.IGNORECASE), "正式论文正文建议删除口语填充词"),
    (re.compile(r"\bactually\b", re.IGNORECASE), "确认是否确有纠偏含义，否则删除"),
)

ZH_FILLERS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"值得注意的是[，,]?"), "直接亮出洞察，删去套话铺垫"),
    (re.compile(r"需要指出的是[，,]?"), "直接陈述事实或限定，删去套话铺垫"),
    (re.compile(r"众所周知[，,]?"), "删去空洞前提，改用具体背景或引用"),
    (re.compile(r"毋庸置疑[，,]?"), "删去主观强词，用证据支撑判断"),
    (re.compile(r"不难看出[，,]?"), "改为直接陈述观察（如“由此观察到”）"),
    (re.compile(r"进行(?:了)?[^，。；]{1,12}的(?:分析|评估|测试|比较|研究|验证)"), "精简动作名词化，直接用动词（如“分析/评估/对比……”）"),
)

EN_PASSIVE_RE = re.compile(
    r"\b(?:is|are|was|were|be|been|being)\s+"
    r"(?:[a-z]+ed|shown|given|done|made|taken|seen|found|built|sent|kept|held|"
    r"written|drawn|chosen|broken|driven|known|stored|fetched|evicted|accessed|"
    r"allocated|updated|invalidated|reduced|improved|evaluated|proposed)"
    r"(?:\s+by\b)?",
    re.IGNORECASE,
)

EN_PAST_REPORT_RE = re.compile(
    r"\b(?:we|our\s+[a-z0-9_-]+|this\s+paper|previous\s+works?|prior\s+works?|"
    r"the\s+authors?|figure\s+\d+|fig\.\s*\d+|table\s+\d+)\s+"
    r"(?:have\s+proposed|had\s+proposed|proposed|presented|evaluated|observed|"
    r"showed|demonstrated|concluded|studied|examined|analyzed|measured|"
    r"implemented|compared|achieved|improved|reduced|outperformed|found|"
    r"designed|introduced|developed)\b",
    re.IGNORECASE,
)

DUPLICATE_WORD_RE = re.compile(r"\b([A-Za-z]{2,})\s+\1\b", re.IGNORECASE)
ROMAN_ITEM_RE = re.compile(r"\(\s*(x|ix|viii|vii|vi|v|iv|iii|ii|i)\s*\)", re.IGNORECASE)
MID_FIG_FULL_RE = re.compile(r"(?<=[a-z,;])\s+Figure\s+(?:\d+|\\ref\{[^}]+\})")
MID_FIG_ABBR_RE = re.compile(r"(?<=[a-z,;])\s+Fig\.\s*(?:\d+|\\ref\{[^}]+\})")
HYPHEN_PAIR_RE = re.compile(r"\b([A-Za-z][A-Za-z0-9]{1,18})-([A-Za-z][A-Za-z0-9]{1,18})\b")

# 明显正常的学术/计算机驼峰专有名词白名单，避免在参考文献检查中误报
KNOWN_CAMEL_TOKENS = {
    "PageRank",
    "GraphBIG",
    "GenomicsBench",
    "XSBench",
    "SpecTLB",
    "McPAT",
    "PowerPC",
    "PyTorch",
    "TensorFlow",
    "OpenMP",
    "JavaScript",
    "GitHub",
    "WikiChip",
    "DeepSpeed",
    "MegatronLM",
    "OpenAI",
    "LaTeX",
    "BibTeX",
    "MacOS",
    "iOS",
    "x86",
    "SubArray",
    "MultiCore",
    "FlashMemory",
    "MLCommons",
    "OneAPI",
    "AscendCL",
}

WEIRD_CAP_RE = re.compile(r"\b([A-Za-z]*[a-z]{2,}[A-Z][a-z]{2,}[A-Za-z]*)\b")
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")

ZH_NUM_MAP = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
TEX_SECTION_RE = re.compile(r"\\(section|subsection|subsubsection)\*?\{([^{}]+)\}")
URL_RE = re.compile(r"https?://\S+")
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")

# 学术设计与建模章识别（排除评测/洞察/结论/相关工作等后文章节）
DESIGN_SECTION_KW_RE = re.compile(
    r"(?:框架|建模|数学模型|系统模型|机制|设计|Design|Mechanism|Framework|Architecture|Overview)",
    re.IGNORECASE,
)
NON_DESIGN_SECTION_KW_RE = re.compile(
    r"(?:结论|洞察|评测|实验|结果|敏感性|相关工作|结语|附录|参考文献|Evaluation|Results?|Insights?|Conclusions?|Related|Appendix|References)",
    re.IGNORECASE,
)
OPEN_QUESTION_SECTION_KW_RE = re.compile(
    r"(?:开放讨论|讨论区|Open\s+Questions?|FAQ)",
    re.IGNORECASE,
)
LIMITATION_SECTION_KW_RE = re.compile(
    r"(?:局限|讨论|边界|方法|附录|Limitations?|Discussion|Methodology|Threats|Appendix)",
    re.IGNORECASE,
)
APPENDIX_OR_REF_KW_RE = re.compile(r"(?:附录|参考文献|Appendix|References)", re.IGNORECASE)
ABSTRACT_KW_RE = re.compile(r"(?:^摘要$|Abstract)", re.IGNORECASE)
ROADMAP_LINE_KW_RE = re.compile(
    r"(?:路线图|以下先介绍|随后依序|本节介绍|本章结构|文章结构|We\s+describe\s+in\s+detail|Roadmap)",
    re.IGNORECASE,
)

# 代码泄露、斜杠黑话与拗口长名词
BARE_SNAKE_CODE_RE = re.compile(r"(?<![A-Za-z0-9_./\\])([a-z]{1,10}_[a-z0-9_]{2,16})(?![A-Za-z0-9_./])")
SCRIPT_CONFIG_CODE_RE = re.compile(r"(?<![A-Za-z0-9_])(?:[A-Z]{1,3}\d+:\d+|DSA\d+|DS\d+/\d+)(?![A-Za-z0-9_])")
SLASH_JARGON_RE = re.compile(r"(?:\d+\s*层/级|浅流水级|深流水级)")
CLUNKY_ZH_NOUN_RE = re.compile(
    r"([^\s，。；：、（）()【】《》“”‘’\"'的与和及或为是在按对由被将把中下上下内外前后则但且使令取达至有无不非更最各每该其并以从于比占超低高均总净给出展示列表呈说采含获得带]{5,}(?:保留率|斜率比|算存比|折算率|放大比))"
)

# 防御性审计补丁套话
AUDIT_PATCH_RE = re.compile(
    r"(?:精确因果)?尚待[^，。；）)]{0,12}(?:消融|验证|实测)|非独立[^，。；）)]{0,8}检验|留待[^，。；）)]{0,12}(?:验证|实测)|模拟器校准参考而非|仅供参考"
)

# 数学公式下标自定义符号提取
MATH_INLINE_OR_DISPLAY_RE = re.compile(r"\$\$([\s\S]+?)\$\$|(?<!\\)\$([^$\n]+?)(?<!\\)\$")
MATH_SUBSCRIPT_SYM_RE = re.compile(
    r"(?<![A-Za-z\\])(\\[a-zA-Z]+|[A-Za-z])_(?:\{((?:[^{}\n]|\{[^{}\n]*\}){1,32})\}|([A-Za-z]{2,12}))"
)
MATH_IGNORED_BASES = {
    r"\sum", r"\prod", r"\min", r"\max", r"\lim", r"\arg", r"\log", r"\exp", r"\inf", r"\sup",
    r"\text", r"\mathrm", r"\mathbb", r"\mathcal", r"\frac", r"\sqrt", r"\left", r"\right",
    r"\le", r"\ge", r"\in", r"\to", r"\cdot", r"\times", r"\approx", r"\triangleq",
}
MATH_DEF_CUE_RE = re.compile(
    r"(?:为|表示|记作|记为|称为|定义为|其中|指|即|单位|上限|下限|比例|系数|容量|带宽|耗时|租金|单价|阈值|门槛|比值|占比|底座|体积|算存比|容宽比|压力比|折算|重叠|写入|"
    r"\b(?:is|are|denotes?|represents?|where|defined\s+as|stands?\s+for|ratio|budget|capacity|bandwidth|cost|threshold|limit|rate|factor)\b)",
    re.IGNORECASE,
)
MATH_ALIAS_CUE_RE = re.compile(r"(?:附录记|图表记|即第|等价于|记作|记为|称为|定义为|写作)")
MD_FIG_CAP_RE = re.compile(r"^>\s*\*\*图\s*(\d+)（([^）]+)）\*\*(.*)$")
MD_FIG_REF_RE = re.compile(r"图\s*(\d+)")
PAREN_PAIR_RE = re.compile(r"（([^（）]+)）|\(([^()]+)\)")


@dataclass
class Finding:
    file: str
    line: int
    rule: str
    severity: str
    message: str
    snippet: str


class ChineseArgumentParser(argparse.ArgumentParser):
    """输出中文帮助信息和常见参数错误。"""

    def format_usage(self) -> str:
        return super().format_usage().replace("usage: ", "用法：", 1)

    def format_help(self) -> str:
        return super().format_help().replace("usage: ", "用法：", 1)

    def error(self, message: str) -> None:
        replacements = (
            ("the following arguments are required:", "缺少必需参数："),
            ("unrecognized arguments:", "无法识别的参数："),
            ("ignored explicit argument", "忽略多余的显式参数"),
            ("expected one argument", "需要一个参数值"),
            ("expected at least one argument", "至少需要一个参数值"),
            ("invalid int value:", "无效的整数值："),
            ("invalid float value:", "无效的浮点数值："),
            ("invalid choice:", "无效的选项："),
            ("choose from", "可选值为"),
            ("not allowed with argument", "不能与以下参数同时使用"),
            ("argument ", "参数 "),
        )
        for source, target in replacements:
            message = message.replace(source, target)
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: 错误：{message}\n")


def detect_language(text: str) -> str:
    zh_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    en_words = len(re.findall(r"\b[A-Za-z]{2,}\b", text))
    if zh_chars >= 20 and zh_chars >= en_words * 0.6:
        return "zh"
    if en_words >= 20 and zh_chars < en_words * 0.25:
        return "en"
    return "mixed"


def strip_non_prose_preserve_lines(text: str, is_tex: bool) -> list[str]:
    """剥离代码块、公式和 LaTeX 注释，同时严格保留原始行号。"""
    lines = text.splitlines()
    cleaned: list[str] = []
    in_md_fence = False
    fence_char = ""
    in_tex_skip_env = False
    skip_env_name = ""
    tex_skip_envs = {"verbatim", "lstlisting", "minted", "equation", "equation*", "align", "align*", "gather", "gather*"}

    for raw in lines:
        line = raw
        stripped = line.strip()

        if not is_tex:
            fence_match = re.match(r"^(?:```+|~~~+)", stripped)
            if fence_match:
                marker = fence_match.group(0)[0]
                if not in_md_fence:
                    in_md_fence = True
                    fence_char = marker
                elif marker == fence_char:
                    in_md_fence = False
                    fence_char = ""
                cleaned.append("")
                continue
            if in_md_fence:
                cleaned.append("")
                continue
            line = re.sub(r"`[^`]+`", " CODE ", line)
        else:
            begin_match = re.search(r"\\begin\{([^}]+)\}", line)
            if begin_match and begin_match.group(1) in tex_skip_envs:
                in_tex_skip_env = True
                skip_env_name = begin_match.group(1)
                cleaned.append("")
                continue
            if in_tex_skip_env:
                if f"\\end{{{skip_env_name}}}" in line:
                    in_tex_skip_env = False
                    skip_env_name = ""
                cleaned.append("")
                continue
            # 去掉非转义的 LaTeX 注释
            line = re.sub(r"(?<!\\)%.*$", "", line)
            # 替换行内数学公式，保留占位词以免误拼前后词
            line = re.sub(r"\$\$[^$]+\$\$", " MATH ", line)
            line = re.sub(r"(?<!\\)\$[^$]+\$", " MATH ", line)
            # 保留常见排版命令里的正文，删除纯命令名
            line = re.sub(r"\\(?:textbf|textit|emph|underline|text|mathrm)\{([^{}]*)\}", r"\1", line)
            line = re.sub(r"\\(?:cite|citep|citet|label|eqref|pageref)\{[^}]*\}", " REF ", line)
            line = re.sub(r"\\(?:section|subsection|subsubsection|paragraph)\*?\{([^{}]*)\}", r"\1.", line)

        cleaned.append(line)
    return cleaned


def group_paragraphs(lines: Sequence[str]) -> list[tuple[int, str]]:
    """按空行切分段落，返回 (段落起始行号, 合并后的段落文本)。"""
    paragraphs: list[tuple[int, str]] = []
    buf: list[str] = []
    start_line = 1
    for idx, line in enumerate(lines, start=1):
        if not line.strip():
            if buf:
                paragraphs.append((start_line, " ".join(buf)))
                buf = []
        else:
            if not buf:
                start_line = idx
            buf.append(line.strip())
    if buf:
        paragraphs.append((start_line, " ".join(buf)))
    return paragraphs


def clip_snippet(text: str, start: int, end: int, radius: int = 36) -> str:
    left = max(0, start - radius)
    right = min(len(text), end + radius)
    snippet = text[left:right].strip()
    if left > 0:
        snippet = "..." + snippet
    if right < len(text):
        snippet = snippet + "..."
    return re.sub(r"\s+", " ", snippet)


def parse_term_rules(raw: str) -> list[tuple[str, list[str]]]:
    rules: list[tuple[str, list[str]]] = []
    if not raw.strip():
        return rules
    for entry in raw.split(","):
        entry = entry.strip()
        if not entry:
            continue
        if ":" not in entry:
            raise ValueError(f"术语规则格式错误（应为 规范名:别名1|别名2）：{entry}")
        canonical, aliases_raw = entry.split(":", 1)
        canonical = canonical.strip()
        aliases = [a.strip() for a in aliases_raw.split("|") if a.strip()]
        if not canonical or not aliases:
            raise ValueError(f"术语规则缺少规范名或别名：{entry}")
        rules.append((canonical, aliases))
    return rules


def check_roman_sequences(
    file_label: str,
    paragraphs: Sequence[tuple[int, str]],
) -> list[Finding]:
    """检测同段内 (i)/(ii)/(iii)... 列表的重复编号或跳号。"""
    findings: list[Finding] = []
    for start_line, para in paragraphs:
        matches = list(ROMAN_ITEM_RE.finditer(para))
        if len(matches) < 2:
            continue

        expected_next: int | None = None
        seen_in_seq: list[tuple[int, re.Match[str]]] = []

        for m in matches:
            num = ROMAN_TO_INT[m.group(1).lower()]
            if num == 1:
                # 开始新的一组序列
                seen_in_seq = [(num, m)]
                expected_next = 2
                continue

            if not seen_in_seq:
                # 段落不是从 (i) 起步，例如单独引用 (iii)，不强行判错，但若后续继续递增则跟踪
                seen_in_seq = [(num, m)]
                expected_next = num + 1
                continue

            prev_num = seen_in_seq[-1][0]
            if num == prev_num:
                findings.append(
                    Finding(
                        file=file_label,
                        line=start_line,
                        rule="roman-sequence",
                        severity="error",
                        message=f"同段罗马数字列表出现重复编号 {m.group(0)}（疑似复制粘贴遗漏递增）",
                        snippet=clip_snippet(para, m.start(), m.end()),
                    )
                )
            elif expected_next is not None and num > expected_next:
                findings.append(
                    Finding(
                        file=file_label,
                        line=start_line,
                        rule="roman-sequence",
                        severity="error",
                        message=(
                            f"同段罗马数字列表跳号：从 ({list(ROMAN_TO_INT.keys())[prev_num - 1]}) "
                            f"直接跳至 {m.group(0)}"
                        ),
                        snippet=clip_snippet(para, m.start(), m.end()),
                    )
                )
                expected_next = num + 1
            elif num < prev_num:
                # 可能是前文另起局部引用，重置
                seen_in_seq = [(num, m)]
                expected_next = num + 1
                continue
            else:
                expected_next = num + 1

            seen_in_seq.append((num, m))
    return findings


def _extract_section_number(title: str) -> int | None:
    m_zh = re.match(r"^\s*([一二三四五六七八九])\s*[、.．]", title)
    if m_zh:
        return ZH_NUM_MAP.get(m_zh.group(1))
    m_ar = re.match(r"^\s*(\d+)(?:\.\d+)?\s*[、.．\s]", title)
    if m_ar:
        return int(m_ar.group(1))
    return None


def _strip_urls_links_code(line: str) -> str:
    s = re.sub(r"`[^`]+`", " ", line)
    s = MD_LINK_RE.sub(r"\1", s)
    s = URL_RE.sub(" ", s)
    return s


def _normalize_math_sym(base: str, sub_raw: str) -> str | None:
    if base in MATH_IGNORED_BASES:
        return None
    sub = re.sub(r"\\(?:text|mathrm|mathbf|mathit|mathcal)\{([^{}]+)\}", r"\1", sub_raw)
    sub = re.sub(r"[{}\\\s]", "", sub)
    # 只检查具描述性的自定义下标（长度 >= 2 且非纯数字或常见单字符索引表达式如 i+1）
    if len(sub) < 2:
        return None
    if re.fullmatch(r"[0-9]+|[a-z][+-][0-9]|[0-9][+-][a-z]", sub):
        return None
    clean_base = base.lstrip("\\")
    return f"{clean_base}_{sub}"


def check_academic_question_marks(file_label: str, raw_lines: Sequence[str], is_tex: bool) -> list[Finding]:
    """检查章节标题与非引言学术正文中的问号/设问句。"""
    findings: list[Finding] = []
    in_fence = False
    section_mode = "intro"  # intro / open / strict

    for idx, raw in enumerate(raw_lines, start=1):
        stripped = raw.strip()
        if not is_tex and re.match(r"^(?:```+|~~~+)", stripped):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if is_tex and stripped.startswith("%"):
            continue

        heading_title: str | None = None
        heading_level = 0
        if not is_tex:
            hm = MD_HEADING_RE.match(stripped)
            if hm:
                heading_level = len(hm.group(1))
                heading_title = hm.group(2)
        else:
            tm = TEX_SECTION_RE.search(stripped)
            if tm:
                heading_level = {"section": 2, "subsection": 3, "subsubsection": 4}[tm.group(1)]
                heading_title = tm.group(2)

        if heading_title is not None:
            if heading_level <= 2:
                if OPEN_QUESTION_SECTION_KW_RE.search(heading_title):
                    section_mode = "open"
                elif re.search(r"(?:引言|Introduction|背景|Background|动机|Motivation|开放讨论)", heading_title, re.IGNORECASE):
                    section_mode = "intro"
                else:
                    section_mode = "strict"
            if section_mode != "open" and ("?" in heading_title or "？" in heading_title):
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="academic-question-mark",
                        severity="error",
                        message="章节标题出现问号（正式学术论文应使用陈述式标题）",
                        snippet=stripped[:90],
                    )
                )
            continue

        if section_mode == "strict":
            clean = _strip_urls_links_code(raw)
            clean = MATH_INLINE_OR_DISPLAY_RE.sub(" ", clean)
            q_match = re.search(r"[?？]", clean)
            if q_match:
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="academic-question-mark",
                        severity="warn",
                        message="正文出现问号/设问句（设计、实验与结论章建议改为陈述式学术表达）",
                        snippet=clip_snippet(clean, q_match.start(), q_match.end()),
                    )
                )
    return findings


def check_design_forward_refs(file_label: str, raw_lines: Sequence[str], is_tex: bool) -> list[Finding]:
    """检查设计/建模章节内是否前向引用或剧透后文实验结果、洞察与结论。"""
    findings: list[Finding] = []
    in_fence = False
    in_design = False
    design_sec_num: int | None = None

    for idx, raw in enumerate(raw_lines, start=1):
        stripped = raw.strip()
        if not is_tex and re.match(r"^(?:```+|~~~+)", stripped):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        top_title: str | None = None
        if not is_tex:
            hm = MD_HEADING_RE.match(stripped)
            if hm and len(hm.group(1)) == 2:
                top_title = hm.group(2)
        else:
            tm = TEX_SECTION_RE.search(stripped)
            if tm and tm.group(1) == "section":
                top_title = tm.group(2)

        if top_title is not None:
            if DESIGN_SECTION_KW_RE.search(top_title) and not NON_DESIGN_SECTION_KW_RE.search(top_title):
                in_design = True
                design_sec_num = _extract_section_number(top_title)
            else:
                in_design = False
                design_sec_num = None
            continue

        if not in_design or not stripped:
            continue
        if ROADMAP_LINE_KW_RE.search(stripped):
            continue

        clean = _strip_urls_links_code(stripped)
        # 1. 前向章节引用（排除附录指针）
        if design_sec_num is not None:
            for m in re.finditer(r"(?:第\s*(\d+)\s*[章\.节]|§\s*(\d+)|Section\s+(\d+))", clean, re.IGNORECASE):
                target_n = int(next(g for g in m.groups() if g is not None))
                if target_n > design_sec_num:
                    findings.append(
                        Finding(
                            file=file_label,
                            line=idx,
                            rule="design-forward-ref",
                            severity="warn",
                            message=(
                                f"设计/建模章（第 {design_sec_num} 章）前向引用后续章节 “{m.group(0)}”"
                                "（机制设计章应严守单向后向引用，不剧透后文结果）"
                            ),
                            snippet=clip_snippet(clean, m.start(), m.end()),
                        )
                    )
        # 2. 前向剧透洞察/结论编号
        for m in re.finditer(r"(?:洞察[一二三四五六七八九\d]+|结论[一二三四\d]+)", clean):
            findings.append(
                Finding(
                    file=file_label,
                    line=idx,
                    rule="design-forward-ref",
                    severity="warn",
                    message=(
                        f"设计/建模章前向剧透后文 “{m.group(0)}”"
                        "（建议将机制原理与后续实验洞察/结论解耦）"
                    ),
                    snippet=clip_snippet(clean, m.start(), m.end()),
                )
            )
    return findings


def check_math_symbol_definitions(file_label: str, raw_lines: Sequence[str], is_tex: bool) -> list[Finding]:
    """解析数学公式中的自定义下标符号，核查首现是否就近释义及是否存在单次孤立符号。"""
    findings: list[Finding] = []
    in_fence = False
    in_appendix = False
    # 收集正文（非附录/非参考文献）所有自定义英文/字母下标符号出现记录
    occ_map: dict[str, list[tuple[int, str, str, bool, int, int, bool]]] = defaultdict(list)

    for idx, raw in enumerate(raw_lines, start=1):
        stripped = raw.strip()
        if not is_tex and re.match(r"^(?:```+|~~~+)", stripped):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if is_tex and stripped.startswith("%"):
            continue
        if not is_tex:
            hm = MD_HEADING_RE.match(stripped)
            if hm and len(hm.group(1)) <= 2 and APPENDIX_OR_REF_KW_RE.search(hm.group(2)):
                in_appendix = True
                continue
        else:
            if r"\appendix" in stripped:
                in_appendix = True
                continue
        if in_appendix:
            continue

        is_table_row = stripped.startswith("|") and stripped.endswith("|")
        line_no_code = re.sub(r"`[^`]+`", " ", raw)
        for mm in MATH_INLINE_OR_DISPLAY_RE.finditer(line_no_code):
            expr = mm.group(1) if mm.group(1) is not None else mm.group(2)
            for sm in MATH_SUBSCRIPT_SYM_RE.finditer(expr):
                base = sm.group(1)
                sub = sm.group(2) if sm.group(2) is not None else sm.group(3)
                sym = _normalize_math_sym(base, sub)
                if sym is None:
                    continue
                # 纯中文下标（如 M_在途、C_整机峰值）自带中文释义，无需按外文符号告警
                if re.search(r"[\u4e00-\u9fff]", sym):
                    continue
                # 判断是否为公式左侧被定义输出量（如 P_max = ...）
                before_in_expr = expr[: sm.start()].strip()
                after_in_expr = expr[sm.end() :].lstrip()
                is_lhs_output = (before_in_expr == "") and bool(
                    re.match(r"^(?:\\text\{[^{}]*\})?\s*(?:=|\\triangleq)", after_in_expr)
                )
                occ_map[sym].append(
                    (idx, sm.group(0), line_no_code, is_table_row, mm.start(), mm.end(), is_lhs_output)
                )

    for sym, occs in occ_map.items():
        first_line, first_raw, line_txt, is_table, m_start, m_end, is_lhs_output = occs[0]
        # 1. 孤立单次符号检查（排除表格行、显式别名与等式左侧输出量）
        if len(occs) == 1 and not is_table and not is_lhs_output:
            window_ctx = line_txt[max(0, m_start - 30) : min(len(line_txt), m_end + 30)]
            if not MATH_ALIAS_CUE_RE.search(window_ctx):
                findings.append(
                    Finding(
                        file=file_label,
                        line=first_line,
                        rule="math-symbol-definition",
                        severity="info",
                        message=(
                            f"公式符号 “{sym}”（{first_raw}）在正文仅出现一次，"
                            "请核对是否冗余或存在易看反的单位换算写法"
                        ),
                        snippet=clip_snippet(line_txt, m_start, m_end),
                    )
                )

        # 2. 首现未就近释义检查（跳过符号表行与显式别名标注）
        if is_table:
            continue
        # 若首现位于独立公式块 $$...$$，检查上一行与下一行是否定义该符号
        is_display = line_txt.strip().startswith("$$")
        if is_display:
            prev_txt = raw_lines[first_line - 2] if first_line >= 2 else ""
            next_txt = raw_lines[first_line] if first_line < len(raw_lines) else ""
            # 寻找紧邻非空前后行
            p_i = first_line - 2
            while p_i >= 0 and not raw_lines[p_i].strip():
                p_i -= 1
            n_i = first_line
            while n_i < len(raw_lines) and not raw_lines[n_i].strip():
                n_i += 1
            near = (raw_lines[p_i] if p_i >= 0 else "") + " " + (raw_lines[n_i] if n_i < len(raw_lines) else "")
            if not MATH_DEF_CUE_RE.search(near):
                findings.append(
                    Finding(
                        file=file_label,
                        line=first_line,
                        rule="math-symbol-definition",
                        severity="warn",
                        message=f"公式符号 “{sym}” 首次出现在独立公式中，前后紧邻句未见释义",
                        snippet=clip_snippet(line_txt, m_start, m_end),
                    )
                )
        else:
            # 抽取首现所在的最小标点/括号分句，检测是否纯公式堆砌而无中文/英文释义
            left_bound = max(
                line_txt.rfind(sep, 0, m_start)
                for sep in ("。", "；", "，", "（", "(", ";", ".")
            )
            right_cands = [
                line_txt.find(sep, m_end)
                for sep in ("。", "；", "，", "）", ")", ";", ".")
            ]
            right_valid = [pos for pos in right_cands if pos != -1]
            right_bound = min(right_valid) if right_valid else len(line_txt)
            clause = line_txt[left_bound + 1 : right_bound]
            clause_no_math = MATH_INLINE_OR_DISPLAY_RE.sub("", clause).strip()
            # 情况 A：被埋在纯公式括号内（如（$u = \min(1, r_{\text{cap}})$）），分句里几乎无自然语言释义
            if len(re.findall(r"[\u4e00-\u9fff]|[A-Za-z]{2,}", clause_no_math)) < 2:
                # 若外层句子紧邻后面紧跟“其中/为...”定义该符号则放行
                after_30 = line_txt[m_end : min(len(line_txt), m_end + 36)]
                if not MATH_DEF_CUE_RE.search(after_30):
                    findings.append(
                        Finding(
                            file=file_label,
                            line=first_line,
                            rule="math-symbol-definition",
                            severity="warn",
                            message=f"公式符号 “{sym}” 首现时嵌套在纯公式分句中且缺少就近中文/英文释义",
                            snippet=clip_snippet(line_txt, m_start, m_end),
                        )
                    )
            else:
                local_ctx = line_txt[max(0, m_start - 40) : min(len(line_txt), m_end + 40)]
                if not MATH_DEF_CUE_RE.search(local_ctx):
                    findings.append(
                        Finding(
                            file=file_label,
                            line=first_line,
                            rule="math-symbol-definition",
                            severity="warn",
                            message=f"公式符号 “{sym}” 首现前后缺少明确释义或物理单位说明",
                            snippet=clip_snippet(line_txt, m_start, m_end),
                        )
                    )
    return findings


def check_jargon_and_code_leak(file_label: str, raw_lines: Sequence[str], is_tex: bool) -> list[Finding]:
    """检测脚本配置代号、斜杠压缩词、裸下划线变量与连缀拗口长名词。"""
    findings: list[Finding] = []
    in_fence = False
    in_appendix = False

    for idx, raw in enumerate(raw_lines, start=1):
        stripped = raw.strip()
        if not is_tex and re.match(r"^(?:```+|~~~+)", stripped):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if is_tex and stripped.startswith("%"):
            continue
        if not is_tex:
            hm = MD_HEADING_RE.match(stripped)
            if hm and len(hm.group(1)) <= 2 and APPENDIX_OR_REF_KW_RE.search(hm.group(2)):
                in_appendix = True
                continue
        if in_appendix:
            continue
        # 跳过纯图片链接行（路径含下划线）
        if re.match(r"^!\[[^\]]*\]\([^)]+\)\s*$", stripped):
            continue

        clean = _strip_urls_links_code(raw)
        clean_no_math = MATH_INLINE_OR_DISPLAY_RE.sub(" ", clean)
        is_caption = stripped.startswith(">") and "**图" in stripped

        # 1. 脚本配置代号（如 M16:1、DSA32、DS1/5）
        for m in SCRIPT_CONFIG_CODE_RE.finditer(clean_no_math):
            findings.append(
                Finding(
                    file=file_label,
                    line=idx,
                    rule="jargon-and-code-leak",
                    severity="warn",
                    message=(
                        f"疑似脚本/实验内部配置代号 “{m.group(0)}” 泄露至正文或图注"
                        "（Tip 10：请转译为外行能读懂的机制短语）"
                    ),
                    snippet=clip_snippet(clean_no_math, m.start(), m.end()),
                )
            )

        # 2. 斜杠压缩黑话（如 5 层/级、浅流水级）
        for m in SLASH_JARGON_RE.finditer(clean_no_math):
            findings.append(
                Finding(
                    file=file_label,
                    line=idx,
                    rule="jargon-and-code-leak",
                    severity="warn",
                    message=(
                        f"发现晦涩压缩表达 “{m.group(0)}”"
                        "（Tip 10：建议展开为具体结构描述，如“每级分到 5 层”）"
                    ),
                    snippet=clip_snippet(clean_no_math, m.start(), m.end()),
                )
            )

        # 3. 裸下划线变量（非图注中呼应图内 ASCII 符号的情形，正文里禁止裸下划线变量）
        if not is_caption:
            for m in BARE_SNAKE_CODE_RE.finditer(clean_no_math):
                token = m.group(1)
                if token in {"torch_npu", "triton_ascend"}:
                    continue
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="jargon-and-code-leak",
                        severity="warn",
                        message=(
                            f"正文出现未入公式块的裸下划线变量 “{token}”"
                            "（Tip 10：请改为中文术语或规范数学公式）"
                        ),
                        snippet=clip_snippet(clean_no_math, m.start(), m.end()),
                    )
                )

        # 4. 连缀拗口长名词（朗读测试）
        for m in CLUNKY_ZH_NOUN_RE.finditer(clean_no_math):
            findings.append(
                Finding(
                    file=file_label,
                    line=idx,
                    rule="jargon-and-code-leak",
                    severity="warn",
                    message=(
                        f"疑似多字堆砌拗口名词 “{m.group(1)}”"
                        "（Tip 10 朗读测试：建议简化为 ≤5 字顺口术语并在首现给定义）"
                    ),
                    snippet=clip_snippet(clean_no_math, m.start(), m.end()),
                )
            )
    return findings


def check_audit_patch_and_paren_bloat(file_label: str, raw_lines: Sequence[str], is_tex: bool) -> list[Finding]:
    """检测摘要过长括号补丁与正文非局限节中的防御性审计补丁套话。"""
    findings: list[Finding] = []
    in_fence = False
    in_abstract = False
    in_limitation = False

    for idx, raw in enumerate(raw_lines, start=1):
        stripped = raw.strip()
        if not is_tex and re.match(r"^(?:```+|~~~+)", stripped):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        if not is_tex:
            hm = MD_HEADING_RE.match(stripped)
            if hm:
                title = hm.group(2).strip()
                if len(hm.group(1)) <= 2:
                    in_abstract = bool(ABSTRACT_KW_RE.search(title))
                    in_limitation = bool(LIMITATION_SECTION_KW_RE.search(title))
                elif LIMITATION_SECTION_KW_RE.search(title):
                    in_limitation = True
                continue
        else:
            if r"\begin{abstract}" in stripped:
                in_abstract = True
                continue
            if r"\end{abstract}" in stripped:
                in_abstract = False
                continue
            tm = TEX_SECTION_RE.search(stripped)
            if tm:
                in_limitation = bool(LIMITATION_SECTION_KW_RE.search(tm.group(2)))
                continue

        clean = _strip_urls_links_code(raw)

        # 1. 摘要过长括号补丁检测
        if in_abstract:
            for pm in PAREN_PAIR_RE.finditer(clean):
                inner = pm.group(1) if pm.group(1) is not None else pm.group(2)
                zh_len = len(re.findall(r"[\u4e00-\u9fff]", inner))
                en_len = len(re.findall(r"[A-Za-z]+", inner))
                if zh_len > 22 or en_len > 18:
                    findings.append(
                        Finding(
                            file=file_label,
                            line=idx,
                            rule="audit-patch-and-paren-bloat",
                            severity="warn",
                            message=(
                                f"摘要中出现过长括号补充（{zh_len} 汉字 / {en_len} 英文词），"
                                "建议将次要条件或边缘例外下沉正文"
                            ),
                            snippet=clip_snippet(clean, pm.start(), pm.end()),
                        )
                    )

        # 2. 非局限节中的防御性审计补丁套话
        if not in_limitation:
            for am in AUDIT_PATCH_RE.finditer(clean):
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="audit-patch-and-paren-bloat",
                        severity="warn",
                        message=(
                            f"非局限章节出现防御性审计补丁套话 “{am.group(0)}”"
                            "（请核查对应支线是否支撑主结论；若无关建议直接删去而非层层打补丁）"
                        ),
                        snippet=clip_snippet(clean, am.start(), am.end()),
                    )
                )
    return findings


def _extract_tex_balanced_pair(text: str, pos: int, open_ch: str = "{", close_ch: str = "}") -> tuple[str | None, int]:
    if pos >= len(text) or text[pos] != open_ch:
        return None, pos
    depth = 0
    brace_depth = 0
    start = pos + 1
    i = pos
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            i += 2
            continue
        if open_ch == "[":
            if ch == "{":
                brace_depth += 1
            elif ch == "}" and brace_depth > 0:
                brace_depth -= 1
            elif brace_depth == 0:
                if ch == "[":
                    depth += 1
                elif ch == "]":
                    depth -= 1
                    if depth == 0:
                        return text[start:i], i + 1
        else:
            if ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
                if depth == 0:
                    return text[start:i], i + 1
        i += 1
    return None, pos


def _unwrap_tex_caption(raw: str) -> str:
    """递归展开 LaTeX 图注格式宏，完整保留数值、小数点、正负号、上下标、数学符号与未知命令边界。"""
    out: list[str] = []
    i = 0
    n = len(raw)
    unwrap = {
        "textbf",
        "textit",
        "emph",
        "texttt",
        "textrm",
        "textsf",
        "mathrm",
        "text",
        "ensuremath",
        "mbox",
        "textsuperscript",
        "textsubscript",
        "nolinkurl",
        "path",
    }
    cnum_map = {"1": "①", "2": "②", "3": "③", "4": "④", "5": "⑤"}
    sym_map = {
        "times": "×",
        "div": "÷",
        "pm": "±",
        "mp": "∓",
        "rightarrow": "→",
        "to": "→",
        "leftarrow": "←",
        "uparrow": "↑",
        "downarrow": "↓",
        "le": "≤",
        "leq": "≤",
        "ge": "≥",
        "geq": "≥",
        "ne": "≠",
        "neq": "≠",
        "approx": "≈",
        "sim": "~",
        "infty": "∞",
        "propto": "∝",
        "varepsilon": "ε",
        "epsilon": "ε",
        "kappa": "κ",
        "beta": "β",
        "gamma": "γ",
        "eta": "η",
        "alpha": "α",
        "rho": "ρ",
        "mu": "μ",
        "tau": "τ",
        "Delta": "Δ",
        "cdot": "·",
        "textperiodcentered": "·",
        "max": "max",
        "min": "min",
        "quad": " ",
        "qquad": " ",
    }
    while i < n:
        ch = raw[i]
        if ch == "\\":
            if i + 1 < n and raw[i + 1] in "%&_$#{}":
                out.append(raw[i + 1])
                i += 2
                continue
            if i + 1 < n and raw[i + 1] in ",;! ":
                i += 2
                continue
            m = re.match(r"\\([A-Za-z]+)\*?", raw[i:])
            if m:
                cmd = m.group(1)
                idx = i + m.end()
                while idx < n and raw[idx].isspace():
                    idx += 1
                if cmd == "cnum":
                    arg, after = _extract_tex_balanced_pair(raw, idx, "{", "}")
                    if arg is not None:
                        out.append(cnum_map.get(arg.strip(), arg.strip()))
                        i = after
                        continue
                if cmd in unwrap:
                    arg, after = _extract_tex_balanced_pair(raw, idx, "{", "}")
                    if arg is not None:
                        out.append(_unwrap_tex_caption(arg))
                        i = after
                        continue
                if cmd in sym_map:
                    out.append(sym_map[cmd])
                    i = idx
                    continue
                # 未知数学/格式命令用显式起止边界包裹，防止 \sin h(x) 与 \sinh(x) 或两侧数字粘连
                out.append(f"<{cmd}>")
                i = idx
                continue
            i += 1
            continue
        if ch in "${}":
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _norm_caption_for_sync(text: str) -> str:
    """严格规范化图注文本：保留大小写（区分 MB/Mb）、小数点、正负号、范围、数学符号与方向符。"""
    s = re.sub(r"^图\s*\d+[（(]", "", text.strip())
    s = _unwrap_tex_caption(s)
    # TeX 范围连字符 -- 与 Unicode en-dash – 统一为 –；单负号 − 与 - 统一为 '-' 并贴紧后续数字
    s = s.replace("---", "—").replace("--", "–").replace("−", "-")
    s = re.sub(r"(?<![\dA-Za-z])-\s+(?=\d)", "-", s)
    # 统一数字千分位逗号（如 4,500 与 4500 等价），绝不删除小数点
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", s)
    # 仅处理变量上标 * 写作 ^* 的等价形式（r^* 与 r* 等价）
    s = s.replace("^*", "*")
    # 仅剥离非数字间的装饰性句点与冒号（保留 1.5、1:2）
    s = re.sub(r"(?<!\d)\.(?!\d)", "", s)
    s = re.sub(r"(?<!\d):(?!\d)", "", s)
    # 保留大小写及 +, -, –, ±, ↑, ↓, *, /, %, <, >, =, ≤, ≥, ×, ÷, →, \unknown 等全部语义字符
    s = re.sub(r"[\s`_（）()【】《》：、，,。;；\"'“”]+", "", s)
    return s


def _extract_caption_numbers(text: str) -> list[str]:
    """提取图注中全部带符号数值与百分比（如 -1.5%、1.5%、15%、22.3），用于独立防漂移核验。"""
    s = re.sub(r"^图\s*\d+[（(]", "", text.strip())
    s = _unwrap_tex_caption(s).replace("---", "—").replace("--", "–").replace("−", "-")
    s = re.sub(r"(?<![\dA-Za-z])-\s+(?=\d)", "-", s)
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", s)
    return re.findall(r"(?:(?<![\d.])[-+])?\d+(?:\.\d+)?%?", s)


def _scan_tex_line_lex_for_figs(line: str) -> str:
    """单遍自左向右词法扫描：先屏蔽 \\verb<delim>...<delim>（保护其中 %），再对外部未转义 % 截断注释。"""
    out: list[str] = []
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch == "\\" and line.startswith(r"\verb", i) and (i + 5 == n or not line[i + 5].isalpha()):
            bs = 0
            j_bs = i - 1
            while j_bs >= 0 and line[j_bs] == "\\":
                bs += 1
                j_bs -= 1
            if bs % 2 == 0:
                j = i + 5
                if j < n and line[j] == "*":
                    j += 1
                if j < n:
                    delim = line[j]
                    end = line.find(delim, j + 1)
                    if end != -1:
                        out.append(" ")
                        i = end + 1
                        continue
        if ch == "%":
            bs = 0
            j_bs = i - 1
            while j_bs >= 0 and line[j_bs] == "\\":
                bs += 1
                j_bs -= 1
            if bs % 2 == 0:
                break
        out.append(ch)
        i += 1
    return "".join(out)


def _strip_tex_comments_and_verbatim_for_figs(raw_lines: Sequence[str]) -> str:
    """逐行剥离行内 \\verb、注释与 verbatim/lstlisting/minted/comment 环境，严格保留行数对应。"""
    out: list[str] = []
    active_env: str | None = None
    begin_re = re.compile(r"\\begin\{(verbatim\*?|lstlisting|minted|comment)\}")
    for ln in raw_lines:
        if active_env is not None:
            end_tok = f"\\end{{{active_env}}}"
            idx = ln.find(end_tok)
            if idx != -1:
                out.append(_scan_tex_line_lex_for_figs(ln[idx + len(end_tok) :]))
                active_env = None
            else:
                out.append("")
            continue
        clean = _scan_tex_line_lex_for_figs(ln)
        mb = begin_re.search(clean)
        if mb:
            env = mb.group(1)
            prefix = clean[: mb.start()]
            rest = clean[mb.end() :]
            end_tok = f"\\end{{{env}}}"
            ei = rest.find(end_tok)
            if ei != -1:
                out.append(prefix + " " + rest[ei + len(end_tok) :])
            else:
                out.append(prefix)
                active_env = env
        else:
            out.append(clean)
    return "\n".join(out)


def _check_tex_figures_and_captions(
    file_label: str,
    raw_lines: Sequence[str],
    captions_dir: Path | None,
) -> list[Finding]:
    """校验 LaTeX figure/figure* 栈式环境配对、\\label/\\ref 死引用以及与 final.caption.txt 的严格一一同步。"""
    findings: list[Finding] = []
    full_text = _strip_tex_comments_and_verbatim_for_figs(raw_lines)

    def _line_of(offset: int) -> int:
        return full_text.count("\n", 0, offset) + 1

    # 栈式检测 figure / figure* 环境配对与起止顺序（拦截 \end{figure}\begin{figure} 与未闭合环境）
    env_stack: list[tuple[str, int]] = []
    fig_spans: list[tuple[int, int, str]] = []
    for em in re.finditer(r"\\(begin|end)\{(figure\*?)\}", full_text):
        kind, env_name = em.group(1), em.group(2)
        if kind == "begin":
            env_stack.append((env_name, em.end()))
        else:
            if not env_stack or env_stack[-1][0] != env_name:
                findings.append(
                    Finding(
                        file=file_label,
                        line=_line_of(em.start()),
                        rule="figure-seq-and-captions",
                        severity="error",
                        message=f"LaTeX \\end{{{env_name}}} 缺少匹配的 \\begin{{{env_name}}}（环境起止顺序错乱）",
                        snippet=em.group(0),
                    )
                )
            else:
                _, body_start = env_stack.pop()
                fig_spans.append((body_start, em.start(), full_text[body_start : em.start()]))
    for env_name, pos_open in env_stack:
        findings.append(
            Finding(
                file=file_label,
                line=_line_of(pos_open),
                rule="figure-seq-and-captions",
                severity="error",
                message=f"LaTeX \\begin{{{env_name}}} 环境未闭合",
                snippet=f"\\begin{{{env_name}}}",
            )
        )

    declared_labels: dict[str, int] = {}
    figs_by_dir: dict[str, list[tuple[int, int, str]]] = defaultdict(list)
    figs_by_idx: dict[int, tuple[int, str, str | None]] = {}

    cap_cmd_re = re.compile(r"\\caption(?![A-Za-z])")
    for fig_idx, (body_start, _, block) in enumerate(fig_spans, start=1):
        base_line = _line_of(body_start)

        cap_text = ""
        cm = cap_cmd_re.search(block)
        if cm:
            pos = cm.end()
            while pos < len(block) and block[pos].isspace():
                pos += 1
            if pos < len(block) and block[pos] == "[":
                _, pos = _extract_tex_balanced_pair(block, pos, "[", "]")
                while pos < len(block) and block[pos].isspace():
                    pos += 1
            extracted, _ = _extract_tex_balanced_pair(block, pos, "{", "}")
            if extracted is not None:
                cap_text = extracted.strip()
        if not cap_text:
            findings.append(
                Finding(
                    file=file_label,
                    line=base_line,
                    rule="figure-seq-and-captions",
                    severity="error",
                    message=f"LaTeX 第 {fig_idx} 个 figure 环境缺少有效 \\caption{{...}}",
                    snippet=block.strip()[:80],
                )
            )

        lm = re.search(r"\\label(?![A-Za-z])\s*\{([^}]+)\}", block)
        if not lm:
            findings.append(
                Finding(
                    file=file_label,
                    line=base_line,
                    rule="figure-seq-and-captions",
                    severity="warn",
                    message=f"LaTeX 第 {fig_idx} 个 figure 环境缺少 \\label{{fig:...}}，无法自动核验引用",
                    snippet=cap_text[:80],
                )
            )
        else:
            lbl = lm.group(1).strip()
            if lbl in declared_labels:
                findings.append(
                    Finding(
                        file=file_label,
                        line=base_line,
                        rule="figure-seq-and-captions",
                        severity="error",
                        message=f"图标签重复：\\label{{{lbl}}}（首次出现在第 {declared_labels[lbl]} 行）",
                        snippet=lbl,
                    )
                )
            else:
                declared_labels[lbl] = base_line

        inc_dir: str | None = None
        im = re.search(r"\\includegraphics(?![A-Za-z])\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}", block)
        if im:
            inc_path = Path(im.group(1).strip())
            if inc_path.parent.name and inc_path.parent.name not in {".", ".."}:
                inc_dir = inc_path.parent.name
                figs_by_dir[inc_dir].append((fig_idx, base_line, cap_text))
        figs_by_idx[fig_idx] = (base_line, cap_text, inc_dir)

    # 无条件校验正文对 fig:* 标签的死引用（支持命令与花括号间合法空白 \ref {fig:...}）
    for rm in re.finditer(r"\\ref(?![A-Za-z])\s*\{(fig:[^}]+)\}", full_text):
        ref_lbl = rm.group(1).strip()
        if ref_lbl not in declared_labels:
            findings.append(
                Finding(
                    file=file_label,
                    line=_line_of(rm.start()),
                    rule="figure-seq-and-captions",
                    severity="error",
                    message=f"LaTeX 正文引用了未定义的图标签：\\ref{{{ref_lbl}}}",
                    snippet=ref_lbl,
                )
            )

    # 严格一一对应校验 LaTeX figure 与 --captions-dir 下 */final.caption.txt
    if captions_dir is not None:
        if not captions_dir.is_dir():
            findings.append(
                Finding(
                    file=file_label,
                    line=1,
                    rule="figure-seq-and-captions",
                    severity="error",
                    message=f"指定的 --captions-dir 目录不存在：{captions_dir}",
                    snippet="",
                )
            )
            return findings
        cap_files = sorted(captions_dir.glob("*/final.caption.txt"))
        if not cap_files:
            findings.append(
                Finding(
                    file=file_label,
                    line=1,
                    rule="figure-seq-and-captions",
                    severity="warn",
                    message=f"在 {captions_dir} 下未找到任何 */final.caption.txt",
                    snippet="",
                )
            )
        consumed_fig_indices: dict[int, str] = {}
        for cf in cap_files:
            txt = cf.read_text(encoding="utf-8", errors="replace").strip()
            dir_name = cf.parent.name
            m_num = re.match(r"^图\s*(\d+)[（(]", txt)
            declared_fig_num = int(m_num.group(1)) if m_num else None

            matched_idx: int | None = None
            line_no = 1
            cap_tex = ""

            if dir_name in figs_by_dir:
                for cand_idx, cand_line, cand_cap in figs_by_dir[dir_name]:
                    if cand_idx not in consumed_fig_indices:
                        matched_idx, line_no, cap_tex = cand_idx, cand_line, cand_cap
                        break
            elif declared_fig_num is not None and declared_fig_num in figs_by_idx:
                cand_line, cand_cap, cand_dir = figs_by_idx[declared_fig_num]
                # 若 LaTeX 明确引用了不同目录（如 f1），禁止由另一个目录（如 f2）按图号兜底冒充
                if cand_dir is not None and cand_dir != dir_name:
                    findings.append(
                        Finding(
                            file=file_label,
                            line=cand_line,
                            rule="figure-seq-and-captions",
                            severity="error",
                            message=f"图件目录不匹配：图 {declared_fig_num} 在 LaTeX 中引用目录 {cand_dir}，不能由 {dir_name}/final.caption.txt 替代",
                            snippet=txt[:80],
                        )
                    )
                    continue
                matched_idx, line_no, cap_tex = declared_fig_num, cand_line, cand_cap

            if matched_idx is None:
                findings.append(
                    Finding(
                        file=file_label,
                        line=1,
                        rule="figure-seq-and-captions",
                        severity="error",
                        message=f"图件目录 {dir_name}/final.caption.txt 未在 LaTeX figure 环境中唯一匹配",
                        snippet=txt[:80],
                    )
                )
                continue

            if matched_idx in consumed_fig_indices:
                findings.append(
                    Finding(
                        file=file_label,
                        line=line_no,
                        rule="figure-seq-and-captions",
                        severity="error",
                        message=f"图 {matched_idx} 被多个外部图注文件重复匹配（{consumed_fig_indices[matched_idx]} 与 {dir_name}）",
                        snippet=txt[:80],
                    )
                )
                continue
            consumed_fig_indices[matched_idx] = dir_name

            if declared_fig_num is not None and declared_fig_num != matched_idx:
                findings.append(
                    Finding(
                        file=file_label,
                        line=line_no,
                        rule="figure-seq-and-captions",
                        severity="error",
                        message=f"图号不一致：{dir_name}/final.caption.txt 标注为图 {declared_fig_num}，但 LaTeX 中排在第 {matched_idx} 幅图",
                        snippet=txt[:80],
                    )
                )
                continue

            nums_tex = _extract_caption_numbers(cap_tex)
            nums_txt = _extract_caption_numbers(txt)
            if nums_tex != nums_txt or _norm_caption_for_sync(cap_tex) != _norm_caption_for_sync(txt):
                findings.append(
                    Finding(
                        file=file_label,
                        line=line_no,
                        rule="figure-seq-and-captions",
                        severity="error",
                        message=f"LaTeX 图注（图 {matched_idx} / {dir_name}）与 {dir_name}/final.caption.txt 存在数值、单位大小写、符号或文字偏差",
                        snippet=cap_tex[:80],
                    )
                )

        for fig_idx, (line_no, cap_tex, inc_dir) in sorted(figs_by_idx.items()):
            if fig_idx not in consumed_fig_indices:
                findings.append(
                    Finding(
                        file=file_label,
                        line=line_no,
                        rule="figure-seq-and-captions",
                        severity="error",
                        message=f"LaTeX 第 {fig_idx} 幅图（目录 {inc_dir or '未知'}）缺少对应的外部 final.caption.txt",
                        snippet=cap_tex[:80],
                    )
                )
    return findings


def check_figure_seq_and_captions(
    file_label: str,
    raw_lines: Sequence[str],
    captions_dir: Path | None,
    is_tex: bool,
) -> list[Finding]:
    """校验 Markdown/LaTeX 文稿图号连贯性、死引用，以及与图件目录 final.caption.txt 的同步。"""
    if is_tex:
        return _check_tex_figures_and_captions(file_label, raw_lines, captions_dir)
    findings: list[Finding] = []

    in_fence = False
    declared: dict[int, tuple[int, str]] = {}
    ref_occs: list[tuple[int, int, str]] = []

    for idx, raw in enumerate(raw_lines, start=1):
        stripped = raw.strip()
        if re.match(r"^(?:```+|~~~+)", stripped):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        cm = MD_FIG_CAP_RE.match(stripped)
        if cm:
            num = int(cm.group(1))
            full_cap = f"图 {num}（{cm.group(2)}）{cm.group(3)}".strip()
            if num in declared:
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="figure-seq-and-captions",
                        severity="error",
                        message=f"图注编号重复：图 {num}（首次出现在第 {declared[num][0]} 行）",
                        snippet=full_cap[:80],
                    )
                )
            else:
                declared[num] = (idx, full_cap)
            continue

        clean = _strip_urls_links_code(raw)
        for rm in MD_FIG_REF_RE.finditer(clean):
            ref_occs.append((idx, int(rm.group(1)), clip_snippet(clean, rm.start(), rm.end())))

    if declared:
        max_n = max(declared.keys())
        expected = set(range(1, max_n + 1))
        missing_nums = sorted(expected - set(declared.keys()))
        if missing_nums:
            findings.append(
                Finding(
                    file=file_label,
                    line=1,
                    rule="figure-seq-and-captions",
                    severity="error",
                    message=f"全篇图号存在跳号，缺失：{', '.join(f'图 {n}' for n in missing_nums)}",
                    snippet="",
                )
            )
        for line_no, ref_num, snip in ref_occs:
            if ref_num not in declared:
                findings.append(
                    Finding(
                        file=file_label,
                        line=line_no,
                        rule="figure-seq-and-captions",
                        severity="error",
                        message=f"正文引用了不存在的图号：图 {ref_num}（文稿已定义图 1–图 {max_n}）",
                        snippet=snip,
                    )
                )

    if captions_dir is not None:
        if not captions_dir.is_dir():
            findings.append(
                Finding(
                    file=file_label,
                    line=1,
                    rule="figure-seq-and-captions",
                    severity="error",
                    message=f"指定的 --captions-dir 目录不存在：{captions_dir}",
                    snippet="",
                )
            )
            return findings
        cap_files = sorted(captions_dir.glob("*/final.caption.txt"))
        if not cap_files:
            findings.append(
                Finding(
                    file=file_label,
                    line=1,
                    rule="figure-seq-and-captions",
                    severity="warn",
                    message=f"在 {captions_dir} 下未找到任何 */final.caption.txt",
                    snippet="",
                )
            )
        for cf in cap_files:
            txt = cf.read_text(encoding="utf-8", errors="replace").strip()
            m_num = re.match(r"^图\s*(\d+)（", txt)
            if not m_num:
                continue
            num = int(m_num.group(1))
            if num not in declared:
                findings.append(
                    Finding(
                        file=file_label,
                        line=1,
                        rule="figure-seq-and-captions",
                        severity="error",
                        message=f"图件目录 {cf.parent.name}/final.caption.txt 声明了图 {num}，但正文缺少对应图注",
                        snippet=txt[:80],
                    )
                )
            elif declared[num][1] != txt:
                findings.append(
                    Finding(
                        file=file_label,
                        line=declared[num][0],
                        rule="figure-seq-and-captions",
                        severity="error",
                        message=f"正文图 {num} 图注与 {cf.parent.name}/final.caption.txt 不一致",
                        snippet=declared[num][1][:80],
                    )
                )
    return findings


def check_document(
    file_label: str,
    text: str,
    *,
    lang_option: str,
    max_en_words: int,
    max_zh_chars: int,
    disabled: set[str],
    term_rules: Sequence[tuple[str, list[str]]],
    is_tex: bool,
    captions_dir: Path | None = None,
) -> list[Finding]:
    findings: list[Finding] = []
    raw_lines = text.splitlines()
    cleaned_lines = strip_non_prose_preserve_lines(text, is_tex=is_tex)
    full_clean = "\n".join(cleaned_lines)
    lang = detect_language(full_clean) if lang_option == "auto" else lang_option
    paragraphs = group_paragraphs(cleaned_lines)

    # 1. 非方法论平铺连接词（Rule 7）
    if "laundry-list" not in disabled:
        if lang in ("en", "mixed"):
            for idx, line in enumerate(cleaned_lines, start=1):
                for m in EN_LAUNDRY_RE.finditer(line):
                    findings.append(
                        Finding(
                            file=file_label,
                            line=idx,
                            rule="laundry-list",
                            severity="warn",
                            message=(
                                f"发现非方法论平铺连接词 “{m.group(1)},”"
                                "（Rule 7：建议改为先报数量再逻辑分组，如 First / Second / Third）"
                            ),
                            snippet=clip_snippet(line, m.start(), m.end()),
                        )
                    )
        if lang in ("zh", "mixed"):
            for start_line, para in paragraphs:
                zh_hits = list(ZH_LAUNDRY_RE.finditer(para))
                if len(zh_hits) >= 2:
                    words = "、".join(m.group(1) for m in zh_hits)
                    findings.append(
                        Finding(
                            file=file_label,
                            line=start_line,
                            rule="laundry-list",
                            severity="warn",
                            message=(
                                f"同段连续出现多个平铺连接词（{words}）"
                                "（Rule 7：建议按逻辑分组并先报数量，如“共有 N 点：第一……第二……”）"
                            ),
                            snippet=clip_snippet(para, zh_hits[0].start(), zh_hits[-1].end()),
                        )
                    )

    # 2. 对比误用 on the other hand / 孤立“另一方面”（Tip 9）
    if "on-the-other-hand" not in disabled:
        for idx, line in enumerate(cleaned_lines, start=1):
            for m in re.finditer(r"\bon the other hand\b", line, re.IGNORECASE):
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="on-the-other-hand",
                        severity="warn",
                        message="发现 “on the other hand”（Tip 9：若表达对比差异而非同一事物的另一面，应改用 “in contrast”）",
                        snippet=clip_snippet(line, m.start(), m.end()),
                    )
                )
        if lang in ("zh", "mixed"):
            for start_line, para in paragraphs:
                if "另一方面" in para and not re.search(r"(?<!另)一方面", para):
                    pos = para.find("另一方面")
                    findings.append(
                        Finding(
                            file=file_label,
                            line=start_line,
                            rule="on-the-other-hand",
                            severity="warn",
                            message="段内孤立出现“另一方面”（Tip 9：若表达对比差异，建议改用“相比之下”或“与之相反”）",
                            snippet=clip_snippet(para, pos, pos + 4),
                        )
                    )

    # 3. 冗余填充词（Tip 3）
    if "filler-words" not in disabled:
        for idx, line in enumerate(cleaned_lines, start=1):
            if lang in ("en", "mixed"):
                for pat, advice in EN_FILLERS:
                    for m in pat.finditer(line):
                        findings.append(
                            Finding(
                                file=file_label,
                                line=idx,
                                rule="filler-words",
                                severity="warn",
                                message=f"冗余表达 “{m.group(0)}”（Tip 3：{advice}）",
                                snippet=clip_snippet(line, m.start(), m.end()),
                            )
                        )
            if lang in ("zh", "mixed"):
                for pat, advice in ZH_FILLERS:
                    for m in pat.finditer(line):
                        findings.append(
                            Finding(
                                file=file_label,
                                line=idx,
                                rule="filler-words",
                                severity="warn",
                                message=f"冗余表达 “{m.group(0)}”（Tip 3：{advice}）",
                                snippet=clip_snippet(line, m.start(), m.end()),
                            )
                        )

    # 4. 长句检查（Rule 4）
    if "long-sentence" not in disabled:
        for start_line, para in paragraphs:
            if lang in ("en", "mixed"):
                # 保护常见缩写不误切句
                protected = re.sub(r"\b(Fig|Eq|Sec|Ref|al|vs|e\.g|i\.e|No)\.", r"\1<DOT>", para)
                for sent in re.split(r"(?<=[.!?])\s+", protected):
                    sent_restored = sent.replace("<DOT>", ".").strip()
                    en_words = re.findall(r"[A-Za-z][A-Za-z0-9'-]*", sent_restored)
                    if len(en_words) > max_en_words:
                        findings.append(
                            Finding(
                                file=file_label,
                                line=start_line,
                                rule="long-sentence",
                                severity="warn",
                                message=f"英文长句达 {len(en_words)} 词（阈值 {max_en_words}；Rule 4：建议拆为简单短句）",
                                snippet=clip_snippet(sent_restored, 0, min(len(sent_restored), 80), radius=0),
                            )
                        )
            if lang in ("zh", "mixed"):
                for sent in re.split(r"[。！？]", para):
                    sent_clean = sent.strip()
                    zh_count = len(re.findall(r"[\u4e00-\u9fff]", sent_clean))
                    if zh_count > max_zh_chars:
                        findings.append(
                            Finding(
                                file=file_label,
                                line=start_line,
                                rule="long-sentence",
                                severity="warn",
                                message=f"中文长句达 {zh_count} 字（阈值 {max_zh_chars}；Rule 4：建议拆分修饰链与并列动作）",
                                snippet=clip_snippet(sent_clean, 0, min(len(sent_clean), 50), radius=0),
                            )
                        )

    # 5. 被动语态初筛（Rule 9，建议性）
    if "passive-voice" not in disabled and lang in ("en", "mixed"):
        for idx, line in enumerate(cleaned_lines, start=1):
            for m in EN_PASSIVE_RE.finditer(line):
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="passive-voice",
                        severity="info",
                        message=f"疑似被动语态 “{m.group(0)}”（Rule 9：请核对能否改为主动语态以凸显主语并缩短句长）",
                        snippet=clip_snippet(line, m.start(), m.end()),
                    )
                )

    # 6. 一般现在时漂移初筛（Rule 5 & Tip 4，建议性）
    if "past-tense" not in disabled and lang in ("en", "mixed"):
        for idx, line in enumerate(cleaned_lines, start=1):
            if YEAR_RE.search(line):
                continue
            for m in EN_PAST_REPORT_RE.finditer(line):
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="past-tense",
                        severity="info",
                        message=f"论文陈述出现非一般现在时 “{m.group(0)}”（Rule 5 / Tip 4：若无历史时点需求，建议统一为一般现在时）",
                        snippet=clip_snippet(line, m.start(), m.end()),
                    )
                )

    # 7. 罗马数字列表编号重复或跳号（Rule 8 & Tip 8）
    if "roman-sequence" not in disabled:
        findings.extend(check_roman_sequences(file_label, paragraphs))

    # 8. 相邻重复词（Rule 8 & Tip 8）
    if "duplicate-word" not in disabled:
        for idx, line in enumerate(cleaned_lines, start=1):
            for m in DUPLICATE_WORD_RE.finditer(line):
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="duplicate-word",
                        severity="error",
                        message=f"相邻重复词 “{m.group(0)}”（Tip 8：请核对并删去多余重复）",
                        snippet=clip_snippet(line, m.start(), m.end()),
                    )
                )

    # 9. 术语与引用风格一致性（Tip 5）
    if "term-consistency" not in disabled:
        # 9a. 用户指定规范术语与禁用别名
        for canonical, aliases in term_rules:
            for alias in aliases:
                pat = re.compile(re.escape(alias), re.IGNORECASE)
                for idx, line in enumerate(cleaned_lines, start=1):
                    for m in pat.finditer(line):
                        findings.append(
                            Finding(
                                file=file_label,
                                line=idx,
                                rule="term-consistency",
                                severity="error",
                                message=f"术语不统一：出现 “{m.group(0)}”，应统一为 “{canonical}”（Tip 5）",
                                snippet=clip_snippet(line, m.start(), m.end()),
                            )
                        )

        # 9b. 句中 Figure N 与 Fig. N 混用检查
        mid_full_lines = [idx for idx, line in enumerate(cleaned_lines, start=1) if MID_FIG_FULL_RE.search(line)]
        mid_abbr_lines = [idx for idx, line in enumerate(cleaned_lines, start=1) if MID_FIG_ABBR_RE.search(line)]
        if mid_full_lines and mid_abbr_lines:
            findings.append(
                Finding(
                    file=file_label,
                    line=mid_abbr_lines[0],
                    rule="term-consistency",
                    severity="warn",
                    message=(
                        f"句中图引风格混用：第 {mid_full_lines[0]} 行附近用 “Figure N”，"
                        f"第 {mid_abbr_lines[0]} 行附近用 “Fig. N”（Tip 5：建议句中统一一种写法）"
                    ),
                    snippet=cleaned_lines[mid_abbr_lines[0] - 1].strip()[:80],
                )
            )

        # 9c. 连字符写法漂移检查（如 L2-TLB 与 L2 TLB 同篇混用）
        if lang in ("en", "mixed"):
            hyphen_map: dict[tuple[str, str], list[tuple[int, str]]] = defaultdict(list)
            for idx, line in enumerate(cleaned_lines, start=1):
                for m in HYPHEN_PAIR_RE.finditer(line):
                    key = (m.group(1).lower(), m.group(2).lower())
                    hyphen_map[key].append((idx, m.group(0)))

            for (w1, w2), occs in hyphen_map.items():
                if w1 in {"non", "sub", "pre", "post", "co", "re", "multi", "semi", "self", "high", "low", "well", "state"}:
                    continue
                spaced_re = re.compile(rf"\b{re.escape(w1)}\s+{re.escape(w2)}\b", re.IGNORECASE)
                spaced_line = None
                for idx, line in enumerate(cleaned_lines, start=1):
                    if spaced_re.search(line):
                        spaced_line = idx
                        break
                if spaced_line is not None:
                    first_h_line, sample_h = occs[0]
                    findings.append(
                        Finding(
                            file=file_label,
                            line=first_h_line,
                            rule="term-consistency",
                            severity="info",
                            message=(
                                f"疑似连字符写法漂移：“{sample_h}”（第 {first_h_line} 行）与空格写法"
                                f"“{w1} {w2}”（第 {spaced_line} 行）同时出现（Tip 5：请核对复合定语或统一术语）"
                            ),
                            snippet=cleaned_lines[first_h_line - 1].strip()[:80],
                        )
                    )

    # 10. 学术标题与正文问号检查
    if "academic-question-mark" not in disabled:
        findings.extend(check_academic_question_marks(file_label, raw_lines, is_tex=is_tex))

    # 11. 设计/建模章前向剧透检查
    if "design-forward-ref" not in disabled:
        findings.extend(check_design_forward_refs(file_label, raw_lines, is_tex=is_tex))

    # 12. 数学公式自定义下标符号定义与孤立符号检查
    if "math-symbol-definition" not in disabled:
        findings.extend(check_math_symbol_definitions(file_label, raw_lines, is_tex=is_tex))

    # 13. 代码代号泄露、斜杠黑话与拗口长名词检查
    if "jargon-and-code-leak" not in disabled:
        findings.extend(check_jargon_and_code_leak(file_label, raw_lines, is_tex=is_tex))

    # 14. 摘要长括号补丁与非局限章防御性审计补丁检查
    if "audit-patch-and-paren-bloat" not in disabled:
        findings.extend(check_audit_patch_and_paren_bloat(file_label, raw_lines, is_tex=is_tex))

    # 15. 图号连贯性与图注文件同步检查
    if "figure-seq-and-captions" not in disabled:
        findings.extend(check_figure_seq_and_captions(file_label, raw_lines, captions_dir, is_tex=is_tex))

    return findings


def check_bib_file(path: Path) -> list[Finding]:
    """检查 BibTeX 文件中的会议名年份冗余、标题异常大小写与重复姓名（Tip 2）。"""
    findings: list[Finding] = []
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    file_label = str(path)

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("%"):
            continue

        # 1. 作者字段相邻重复词
        if re.match(r"author\s*=", stripped, re.IGNORECASE):
            for m in DUPLICATE_WORD_RE.finditer(stripped):
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="bib-format",
                        severity="error",
                        message=f"BibTeX 作者名出现相邻重复词 “{m.group(0)}”（Tip 2）",
                        snippet=stripped[:90],
                    )
                )

        # 2. booktitle 中夹带 4 位年份（容易导致最终渲染出 “In MICRO 2021, 2021”）
        if re.match(r"booktitle\s*=", stripped, re.IGNORECASE):
            if YEAR_RE.search(stripped):
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="bib-format",
                        severity="warn",
                        message="BibTeX booktitle 字段含年份数字，易与 year 字段重复输出（Tip 2：建议统一会议简称格式）",
                        snippet=stripped[:90],
                    )
                )

        # 3. title 中异常词中大写（如 RethInking / ImplicatiOns）
        if re.match(r"title\s*=", stripped, re.IGNORECASE):
            for m in WEIRD_CAP_RE.finditer(stripped):
                token = m.group(1)
                if token in KNOWN_CAMEL_TOKENS:
                    continue
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="bib-format",
                        severity="warn",
                        message=f"BibTeX 标题出现疑似异常词中大写 “{token}”（Tip 2：请核对拼写与大括号保护）",
                        snippet=stripped[:90],
                    )
                )

    return findings


def run_selftest() -> int:
    """运行内置自测，验证核心规则检出与干净样本零误报。"""
    sample_en = """% LaTeX comment with Also, on the other hand, and (iv) (iv) should be ignored
Previous works have proposed large hardware TLBs.
In addition, they require high power. Moreover, they increase latency.
On the other hand, our PTW Cost Estimator is evaluated by our simulator in a very long sentence that keeps adding more and more words without splitting into simple sentences so that we can verify whether the sentence length threshold triggers cleanly on overly convoluted prose.
Our design (i) is fast, (ii) is transparent, (iii) avoids contiguous memory, (iv) supports huge pages, and (iv) has low area overhead.
We extend the simulator to model: (i) TLBs, (ii) radix PTW, (iii) PWCs, (iv) nested paging, and (vi) timing.
We compare the the results in Figure 2 and also in Fig. 3 using L2-TLB and L2 TLB.
More recently, in order to reduce latency, we use PTW Cost Estimator.
"""
    term_rules = parse_term_rules("PTW-CP:PTW Cost Estimator")
    en_findings = check_document(
        "<selftest-en.tex>",
        sample_en,
        lang_option="en",
        max_en_words=30,
        max_zh_chars=65,
        disabled=set(),
        term_rules=term_rules,
        is_tex=True,
    )
    en_rules = {f.rule for f in en_findings}
    expected_en = {
        "laundry-list",
        "on-the-other-hand",
        "filler-words",
        "long-sentence",
        "passive-voice",
        "past-tense",
        "roman-sequence",
        "duplicate-word",
        "term-consistency",
    }
    missing = expected_en - en_rules
    if missing:
        print(f"自测失败：英文测试缺少预期规则检出：{sorted(missing)}", file=sys.stderr)
        return 1

    # 检查罗马数字既抓重复又抓跳号
    roman_msgs = [f.message for f in en_findings if f.rule == "roman-sequence"]
    if not (any("重复" in m for m in roman_msgs) and any("跳号" in m for m in roman_msgs)):
        print(f"自测失败：roman-sequence 未同时检出重复与跳号：{roman_msgs}", file=sys.stderr)
        return 1

    # 中文测试
    sample_zh = """```python
# 代码块内 此外 另外 值得注意的是 应被忽略
print("值得注意的是")
```

该方法降低了延迟。此外，该方法减少了面积开销。另外，该方法不需要修改操作系统。另一方面，传统方案开销过高。值得注意的是，我们对系统进行了详细的分析，并且把很多本应拆分成独立短句的逻辑全部塞进了一句超过六十五个汉字且包含大量冗余修饰语的冗长复句之中以便验证脚本能否准确识别长句并提示拆分。
"""
    zh_findings = check_document(
        "<selftest-zh.md>",
        sample_zh,
        lang_option="zh",
        max_en_words=35,
        max_zh_chars=65,
        disabled=set(),
        term_rules=[],
        is_tex=False,
    )
    zh_rules = {f.rule for f in zh_findings}
    expected_zh = {"laundry-list", "on-the-other-hand", "filler-words", "long-sentence"}
    if not expected_zh.issubset(zh_rules):
        print(f"自测失败：中文测试缺少预期规则：{sorted(expected_zh - zh_rules)}", file=sys.stderr)
        return 1

    # 干净样本应零告警（含 SafariWiki 规定的 Related Work 完成时开篇与正常“一方面……另一方面”）
    clean_en = """Address translation is a performance bottleneck in data-intensive workloads.
We present Victima, a software-transparent mechanism that increases translation reach.
Victima has two main components. First, PTW-CP identifies costly-to-translate pages. Second, a TLB-aware replacement policy keeps TLB blocks in the L2 cache.
In contrast, large hardware TLBs incur high area and power overheads.
Figure 1 shows the speedup of Victima over the baseline system.
We make two key observations. First, Victima improves performance by 7.4% on average. Second, Victima matches an optimistic 128K-entry L2 TLB.
We conclude that repurposing underutilized cache blocks improves address translation efficiency.
To our knowledge, Victima is the first mechanism to store TLB entries in the L2 cache. We have already compared extensively to prior works in Section 9.
"""
    clean_findings = check_document(
        "<selftest-clean.tex>",
        clean_en,
        lang_option="en",
        max_en_words=35,
        max_zh_chars=65,
        disabled=set(),
        term_rules=term_rules,
        is_tex=True,
    )
    if clean_findings:
        print(f"自测失败：干净英文样本出现误报：{clean_findings}", file=sys.stderr)
        return 1

    clean_zh = """一方面，扩大硬件 TLB 能减少页表遍历次数；另一方面，硬件面积与访问延迟随之上升。
本文提出三项改进：第一，复用低利用率缓存块；第二，引入开销预测器；第三，改进替换策略。
"""
    clean_zh_findings = check_document(
        "<selftest-clean.md>",
        clean_zh,
        lang_option="zh",
        max_en_words=35,
        max_zh_chars=65,
        disabled=set(),
        term_rules=[],
        is_tex=False,
    )
    if clean_zh_findings:
        print(f"自测失败：干净中文样本出现误报：{clean_zh_findings}", file=sys.stderr)
        return 1

    # 新增 6 条学术建模与中文可读性门禁自测
    sample_new_bad = """## 摘要
本文给出结论（固定任务省时口径下 6 TB 回本上限为 15.2 美元且 8 TB 为 11.4 美元并另扣扩展卡费与维保）。

## 三、多约束建模设计框架
### 3.1 卸什么？
由第 5 章洞察二可知，设容量允许区间为 $r \\in [0, u]$（$u = \\min(1, r_{\\text{cap}})$）。令 $C_{\\text{GB}} = 1000\\,C_{\\text{TB}}$。

## 四、评测结果
图 1 与图 3 展示 M16:1 与 5 层/级 浅流水级下的免重算算量保留率和 eta_slope。精确因果尚待控制变量消融验证，非独立零误差检验。

> **图 1（示例图一）**。说明。
> **图 3（示例图三）**。跳过了图 2。
"""
    new_findings = check_document(
        "<selftest-new.md>",
        sample_new_bad,
        lang_option="zh",
        max_en_words=35,
        max_zh_chars=65,
        disabled=set(),
        term_rules=[],
        is_tex=False,
    )
    new_rules = {f.rule for f in new_findings}
    expected_new = {
        "academic-question-mark",
        "design-forward-ref",
        "math-symbol-definition",
        "jargon-and-code-leak",
        "audit-patch-and-paren-bloat",
        "figure-seq-and-captions",
    }
    missing_new = expected_new - new_rules
    if missing_new:
        print(f"自测失败：新增 6 条规则缺少预期检出：{sorted(missing_new)}", file=sys.stderr)
        return 1

    # 干净建模样本应零误报
    sample_new_clean = """## 摘要
本文构建多约束建模框架，优先筛选高性价比张量并吃透主机内存。

## 三、多约束建模设计框架
### 3.1 容量上限与卸载窗口
记单机可用空间最多装下的激活占比为容量上限比例 $r_{\\text{cap}}$，并记可行上限 $u = \\min(1, r_{\\text{cap}})$。
在容量区间 $r \\in [0, u]$ 内，步时随 $r$ 线性下降；完整证明见附录定理 A.1。

## 四、评测结果
图 1 展示每级分到 5 层的模型在不同容量下的省算保留率（相对全量保留的可省重算比例）。

> **图 1（容量扫描与省算保留率）**。说明完整清晰。

## 五、局限与讨论
精确因果尚待真机控制变量消融验证。
"""
    clean_new_findings = check_document(
        "<selftest-new-clean.md>",
        sample_new_clean,
        lang_option="zh",
        max_en_words=35,
        max_zh_chars=65,
        disabled=set(),
        term_rules=[],
        is_tex=False,
    )
    if clean_new_findings:
        print(f"自测失败：干净建模样本出现误报：{clean_new_findings}", file=sys.stderr)
        return 1

    # BibTeX 检查自测
    import tempfile

    bib_sample = """@inproceedings{demo2021,
  author = {Mohan Kumar Kumar and Jane Doe},
  title = {RethInking TLB Designs and Performance ImplicatiOns},
  booktitle = {MICRO 2021},
  year = {2021}
}
"""
    with tempfile.NamedTemporaryFile("w", suffix=".bib", delete=False, encoding="utf-8") as tmp:
        tmp.write(bib_sample)
        tmp_path = Path(tmp.name)
    try:
        bib_findings = check_bib_file(tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)
    if len(bib_findings) < 4:
        print(f"自测失败：BibTeX 检查条目不足（预期 >=4，实际 {len(bib_findings)}）：{bib_findings}", file=sys.stderr)
        return 1

    # LaTeX figure/caption/label 同步、数值/符号防漂移与边界反例自测
    with tempfile.TemporaryDirectory(prefix="paper_lint_tex_fig_") as td:
        td_path = Path(td)
        cap_dir = td_path / "studio"
        (cap_dir / "fig01").mkdir(parents=True)
        (cap_dir / "fig01" / "final.caption.txt").write_text("图 1（系统总览）。Gain 1.5%。", encoding="utf-8")
        tex_ok = (
            "\\begin{figure*}[t]\n"
            "\\captionsetup{font=small}\n"
            "\\includegraphics[width=\\textwidth]{../studio/fig01/final.pdf}\n"
            "\\caption[Pre{]}]{\\textbf{系统总览。} Gain 1.5\\%。}\n"
            "\\label{fig:overview}\n"
            "\\end{figure*}\n"
            "见图~\\ref{fig:overview}。\n"
        )
        ok_res = check_figure_seq_and_captions("ok.tex", tex_ok.splitlines(), cap_dir, is_tex=True)
        if ok_res:
            print(f"自测失败：合法 LaTeX 图注同步产生误报：{ok_res}", file=sys.stderr)
            return 1
        # 反例：十倍数值漂移、正负号反转、图号错位、\pm / \uparrow / 单位大小写 MB vs Mb、重复目录图注、错目录兜底、逆序环境、\verb|100%| \ref {fig:ghost}
        for bad_cap, desc in [
            ("图 1（系统总览）。Gain 15%。", "十倍数值漂移"),
            ("图 1（系统总览）。Gain −1.5%。", "正负号反转"),
            ("图 99（系统总览）。Gain 1.5%。", "图号错位"),
        ]:
            (cap_dir / "fig01" / "final.caption.txt").write_text(bad_cap, encoding="utf-8")
            res = check_figure_seq_and_captions("drift.tex", tex_ok.splitlines(), cap_dir, is_tex=True)
            if not res:
                print(f"自测失败：LaTeX 图注反例「{desc}」未被检出。", file=sys.stderr)
                return 1
        # \pm / \uparrow / MB vs Mb
        tex_sym = (
            "\\begin{figure}[t]\\includegraphics{../studio/fig01/final.pdf}"
            "\\caption{Gain $1\\pm 2$, $1\\uparrow$, 1.5 MB}\\label{fig:s}\\end{figure}\n"
        )
        (cap_dir / "fig01" / "final.caption.txt").write_text("图 1（Gain 1±2, 1↑, 1.5 MB）", encoding="utf-8")
        if check_figure_seq_and_captions("sym_ok.tex", tex_sym.splitlines(), cap_dir, is_tex=True):
            print("自测失败：合法 \\pm / \\uparrow / MB 图注产生误报。", file=sys.stderr)
            return 1
        for bad_sym, desc in [
            ("图 1（Gain 12, 1↑, 1.5 MB）", "吞并 \\pm"),
            ("图 1（Gain 1±2, 1↓, 1.5 MB）", "箭头反转"),
            ("图 1（Gain 1±2, 1↑, 1.5 Mb）", "单位大小写 MB vs Mb"),
        ]:
            (cap_dir / "fig01" / "final.caption.txt").write_text(bad_sym, encoding="utf-8")
            if not check_figure_seq_and_captions("sym_bad.tex", tex_sym.splitlines(), cap_dir, is_tex=True):
                print(f"自测失败：LaTeX 图注反例「{desc}」未被检出。", file=sys.stderr)
                return 1
        # 反例：\sin h(x) 与 \sinh(x) 命令边界不得粘连判等
        tex_sin1 = "\\begin{figure}[t]\\includegraphics{../studio/fig01/final.pdf}\\caption{Curve $\\sin h(x)$}\\label{fig:sin}\\end{figure}\n"
        (cap_dir / "fig01" / "final.caption.txt").write_text("图 1（Curve $\\sinh(x)$）", encoding="utf-8")
        if not check_figure_seq_and_captions("sin_bad.tex", tex_sin1.splitlines(), cap_dir, is_tex=True):
            print("自测失败：\\sin h(x) 与 \\sinh(x) 命令边界粘连未被拦截。", file=sys.stderr)
            return 1
        # 重复外部图注目录 & 错目录兜底
        (cap_dir / "fig01" / "final.caption.txt").write_text("图 1（系统总览）。Gain 1.5%。", encoding="utf-8")
        (cap_dir / "fig01_dup").mkdir(parents=True)
        (cap_dir / "fig01_dup" / "final.caption.txt").write_text("图 1（系统总览）。Gain 1.5%。", encoding="utf-8")
        if not check_figure_seq_and_captions("dup_dir.tex", tex_ok.splitlines(), cap_dir, is_tex=True):
            print("自测失败：重复外部图注目录未被拦截。", file=sys.stderr)
            return 1
        (cap_dir / "fig01_dup" / "final.caption.txt").unlink()
        (cap_dir / "fig01_dup").rmdir()
        # 反例：\verb|100%| \ref {fig:ghost}、逆序环境、未闭合环境
        if not check_figure_seq_and_captions("ghost.tex", ["\\verb|100%| 见图~\\ref {fig:ghost}。"], None, is_tex=True):
            print("自测失败：\\verb|100%| 后带空格 \\ref {fig:ghost} 未被拦截。", file=sys.stderr)
            return 1
        if not check_figure_seq_and_captions("rev.tex", ["\\end{figure}\\begin{figure}"], None, is_tex=True):
            print("自测失败：逆序 \\end{figure}\\begin{figure} 未被拦截。", file=sys.stderr)
            return 1
        two_figs = tex_ok + (
            "\\begin{figure}[t]\n\\includegraphics{../studio/fig02/final.pdf}\n"
            "\\caption{第二图}\n\\label{fig:two}\n\\end{figure}\n"
        )
        if not check_figure_seq_and_captions("two.tex", two_figs.splitlines(), cap_dir, is_tex=True):
            print("自测失败：第二幅图缺少外部 final.caption.txt 未被拦截。", file=sys.stderr)
            return 1
        if not check_figure_seq_and_captions("unclosed.tex", ["\\begin{figure}[t]", "\\caption{X}"], None, is_tex=True):
            print("自测失败：未闭合 figure 环境未被拦截。", file=sys.stderr)
            return 1

    print("自测通过：所有中英文挑刺规则、LaTeX 图注数值/符号防漂移核验、干净样本零误报与 BibTeX 检查均符合预期。")
    return 0


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = ChineseArgumentParser(
        add_help=False,
        description="按 SAFARI 论文写作规范对 .tex/.md/.txt 文稿和 .bib 参考文献做机械挑刺初筛。",
    )
    parser._positionals.title = "位置参数"
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示此帮助信息并退出")
    parser.add_argument("files", nargs="*", help="待检查文稿路径；省略且未指定 --selftest/--bib 时从标准输入读取")
    parser.add_argument(
        "--lang",
        choices=("auto", "en", "zh", "mixed"),
        default="auto",
        help="文稿语言模式（默认 auto 自动识别）",
    )
    parser.add_argument("--max-en-words", type=int, default=35, help="英文长句告警词数阈值（默认 35）")
    parser.add_argument("--max-zh-chars", type=int, default=65, help="中文长句告警字数阈值（默认 65）")
    parser.add_argument(
        "--terms",
        default="",
        help="自定义术语一致性规则，格式为“规范名:禁用别名1|别名2,规范名2:别名3”",
    )
    parser.add_argument("--bib", action="append", default=[], help="额外检查的 BibTeX 文件路径（可重复传入）")
    parser.add_argument(
        "--captions-dir",
        default="",
        help="图件工作目录路径（用于校验 */final.caption.txt 与正文图注逐字一致）",
    )
    parser.add_argument(
        "--disable",
        default="",
        help=f"以逗号分隔禁用规则（可选：{', '.join(ALL_RULES)}）",
    )
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出结果")
    parser.add_argument("--selftest", action="store_true", help="运行内置自测并退出")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)

    if args.selftest:
        return run_selftest()

    if args.max_en_words < 5 or args.max_zh_chars < 10:
        print("错误：长句阈值过小（--max-en-words >= 5，--max-zh-chars >= 10）。", file=sys.stderr)
        return 2

    disabled = {item.strip() for item in args.disable.split(",") if item.strip()}
    unknown_rules = disabled - set(ALL_RULES)
    if unknown_rules:
        print(f"错误：未知的规则名：{', '.join(sorted(unknown_rules))}", file=sys.stderr)
        return 2

    try:
        term_rules = parse_term_rules(args.terms)
    except ValueError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2

    captions_dir = Path(args.captions_dir) if args.captions_dir else None
    findings: list[Finding] = []

    if args.files:
        for raw_path in args.files:
            path = Path(raw_path)
            if not path.is_file():
                print(f"错误：找不到待检查文件：{path}", file=sys.stderr)
                return 2
            text = path.read_text(encoding="utf-8", errors="replace")
            is_tex = path.suffix.lower() in {".tex", ".ltx"}
            findings.extend(
                check_document(
                    str(path),
                    text,
                    lang_option=args.lang,
                    max_en_words=args.max_en_words,
                    max_zh_chars=args.max_zh_chars,
                    disabled=disabled,
                    term_rules=term_rules,
                    is_tex=is_tex,
                    captions_dir=captions_dir,
                )
            )
    elif not args.bib:
        stdin_text = sys.stdin.read()
        findings.extend(
            check_document(
                "<stdin>",
                stdin_text,
                lang_option=args.lang,
                max_en_words=args.max_en_words,
                max_zh_chars=args.max_zh_chars,
                disabled=disabled,
                term_rules=term_rules,
                is_tex=False,
                captions_dir=captions_dir,
            )
        )

    if "bib-format" not in disabled:
        for raw_bib in args.bib:
            bib_path = Path(raw_bib)
            if not bib_path.is_file():
                print(f"错误：找不到 BibTeX 文件：{bib_path}", file=sys.stderr)
                return 2
            findings.extend(check_bib_file(bib_path))

    severity_rank = {"error": 0, "warn": 1, "info": 2}
    findings.sort(key=lambda item: (item.file, item.line, severity_rank.get(item.severity, 9), item.rule))

    counts = {
        "error": sum(1 for f in findings if f.severity == "error"),
        "warn": sum(1 for f in findings if f.severity == "warn"),
        "info": sum(1 for f in findings if f.severity == "info"),
    }

    if args.json:
        payload = {
            "summary": {"total": len(findings), **counts},
            "findings": [asdict(f) for f in findings],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        if not findings:
            print("检查完成：未发现机械规则告警（零告警不替代人工结构与语义审查）。")
        else:
            severity_zh = {"error": "严重", "warn": "警告", "info": "提示"}
            for f in findings:
                tag = severity_zh.get(f.severity, f.severity)
                print(f"[{tag}] {f.file}:{f.line} ({f.rule}) {f.message}")
                if f.snippet:
                    print(f"  片段：{f.snippet}")
            print(
                f"\n汇总：共 {len(findings)} 项"
                f"（严重 {counts['error']} / 警告 {counts['warn']} / 提示 {counts['info']}）。"
            )

    return 1 if counts["error"] > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
