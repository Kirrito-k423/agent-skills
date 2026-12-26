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
            ("expected one argument", "需要一个值"),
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
) -> list[Finding]:
    findings: list[Finding] = []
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

    print("自测通过：所有中英文挑刺规则、干净样本零误报与 BibTeX 检查均符合预期。")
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
