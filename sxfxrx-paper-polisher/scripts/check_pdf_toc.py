#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pymupdf"]
# ///
"""论文 PDF 目录（侧边栏书签大纲 + 可选内嵌可点击目录）校验与安全书签补注脚本。

支持 Markdown（--md）与 LaTeX（--tex，含 \\input/\\include 展开、嵌套宏清理、章节树父子归属对账与 .toc 页码交叉核验）。
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Sequence

try:
    import pymupdf
except ImportError as exc:  # pragma: no cover
    print(
        "错误：缺少 PyMuPDF 依赖，请使用 `uv run --no-project --with pymupdf python3 scripts/check_pdf_toc.py ...` 运行。",
        file=sys.stderr,
    )
    raise SystemExit(2) from exc

MD_HEADING_RE = re.compile(r"^(#{2,4})\s+(.+?)\s*$")
TEX_SECTION_CMD_RE = re.compile(r"\\(section|subsection|subsubsection)(\*?)(?![A-Za-z])")
TEX_ADDCONTENTS_RE = re.compile(r"\\addcontentsline(?![A-Za-z])\s*\{toc\}\s*\{(section|subsection|subsubsection)\}\s*")
TEX_PDFBOOKMARK_RE = re.compile(r"\\pdfbookmark(?![A-Za-z])\s*(?:\[([^\]]*)\])?\s*")
TEX_INPUT_RE = re.compile(r"\\(input|include)(?![A-Za-z])\s*(?:\{([^}]+)\}|([^\s%\\{}]+))")
INLINE_TOC_TITLE_RE = re.compile(
    r"(?:^|\n)\s*(?:目\s*录|文章目录|内容目录|Table\s+of\s+Contents|Contents)\s*(?:\n|$)",
    re.IGNORECASE,
)
TOC_DOT_LEADER_RE = re.compile(r"(?:\.{3,}|…{2,}|·{3,})\s*\d+\s*$")

# 仅剥离单次合法自动节号前缀（绝不使用外层 + 避免误吞正文编号/英文冠词）
SINGLE_BOOKMARK_PREFIX_RE = re.compile(
    r"^\s*(?:"
    r"第\s*[0-9一二三四五六七八九十百]+\s*[章节部分][\s:：、.．]*"
    r"|附录\s*[A-Z]?(?:\.\d+)*[\s:：、.．]*"
    r"|\d+(?:\.\d+)*[\s:：、.．]+"
    r"|(?:[IVX]{1,6})[\.．:：、]\s*"
    r"|(?:[IVX]{2,6})\s+"
    r"|[A-Z](?:\.\d+)+[\s:：、.．]+"
    r"|[A-Z][\.．:：、]\s*"
    r"|[A-Z]\s+(?=[\u4e00-\u9fff])"
    r"|[一二三四五六七八九十]+[、.．]\s*"
    r")"
)

UNWRAP_TEX_MACROS = {
    "textbf",
    "textit",
    "emph",
    "texttt",
    "textrm",
    "textsf",
    "mathrm",
    "text",
    "textsc",
    "underline",
    "mbox",
    "MakeUppercase",
    "MakeLowercase",
    "nolinkurl",
    "path",
    "ensuremath",
}
DROP_TEX_MACROS = {"label", "ref", "eqref", "cite", "citep", "citet", "footnote", "index"}
SPECIAL_WORD_MACROS = {
    "LaTeX": "LaTeX",
    "TeX": "TeX",
    "XeLaTeX": "XeLaTeX",
    "XeTeX": "XeTeX",
    "LuaLaTeX": "LuaLaTeX",
    "BibTeX": "BibTeX",
    "times": "×",
    "div": "÷",
    "to": "→",
    "rightarrow": "→",
    "le": "≤",
    "leq": "≤",
    "ge": "≥",
    "geq": "≥",
    "textperiodcentered": "·",
}
CNUM_MAP = {"1": "①", "2": "②", "3": "③", "4": "④", "5": "⑤"}


class ChineseArgumentParser(argparse.ArgumentParser):
    """输出完整中文帮助信息和常见参数错误。"""

    def format_usage(self) -> str:
        return super().format_usage().replace("usage: ", "用法：", 1)

    def format_help(self) -> str:
        return super().format_help().replace("usage: ", "用法：", 1)

    def error(self, message: str) -> None:
        # 完整短语优先替换，再做通用词替换，避免中英混杂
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


def _norm_for_match(text: str) -> str:
    """保留数值范围（含空格如 1 – 2）、比例（含空格如 1 : 2）、小数点（1.2）与带空格负号（- 1.5），仅清理装饰性标点与空白。"""
    s = text.strip().replace("−", "-")
    # 统一 TeX 双横线范围为 –，先折叠数字间范围/比例及负号周围空白，避免后续剥离标点把两数拼合
    s = s.replace("--", "–")
    s = re.sub(r"(?<=\d)\s*([–—:])\s*(?=\d)", r"\1", s)
    s = re.sub(r"(?<![\dA-Za-z])-\s+(?=\d)", "-", s)
    # 剔除非数字之间的装饰性点号、冒号、连字符与破折号（保留 1.2、1:2、1–2、-1.5）
    s = re.sub(r"(?<!\d)\.(?!\d)", "", s)
    s = re.sub(r"(?<!\d):(?!\d)", "", s)
    s = re.sub(r"(?<!\d)[–—](?!\d)", "", s)
    s = re.sub(r"-(?!\d)", "", s)
    s = re.sub(r"[\s`*_~（）()【】《》：、，,。;；“”\"']+", "", s)
    return s.lower()


def _strip_single_bookmark_prefix(title: str) -> str:
    """仅从 PDF 书签标题开头剥离一次合法自动节号前缀。"""
    m = SINGLE_BOOKMARK_PREFIX_RE.match(title.strip())
    if not m:
        return title.strip()
    rest = title.strip()[m.end() :].strip()
    return rest if rest else title.strip()


def _clean_md_heading(raw: str) -> str:
    s = raw.strip()
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = re.sub(r"\$([^$]+)\$", r"\1", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def _scan_tex_line_lex(line: str) -> str:
    """单遍自左向右词法扫描：先按状态吞并 \\verb<delim>...<delim>（保护其中的 %），仅对外部未转义 % 截断注释。"""
    out: list[str] = []
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch == "\\":
            # 识别 \verb 或 \verb*（要求后续非字母，且前面反斜杠数为偶数，避免 \\verb 误判）
            if line.startswith(r"\verb", i) and (i + 5 == n or not line[i + 5].isalpha()):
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
            out.append(ch)
            i += 1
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


def _strip_comments_and_verbatim(raw_text: str) -> str:
    """状态机逐行剥离行内 \\verb、注释与 verbatim/lstlisting/minted/comment 环境（\\verb 内 % 与注释内 \\begin{verbatim} 均正确处理）。"""
    out_lines: list[str] = []
    active_env: str | None = None
    begin_re = re.compile(r"\\begin\{(verbatim\*?|lstlisting|minted|comment)\}")

    for raw in raw_text.splitlines():
        if active_env is not None:
            end_tok = f"\\end{{{active_env}}}"
            idx = raw.find(end_tok)
            if idx != -1:
                out_lines.append(_scan_tex_line_lex(raw[idx + len(end_tok) :]))
                active_env = None
            else:
                out_lines.append("")
            continue

        clean = _scan_tex_line_lex(raw)
        m_beg = begin_re.search(clean)
        if m_beg:
            env = m_beg.group(1)
            prefix = clean[: m_beg.start()]
            rest = clean[m_beg.end() :]
            end_tok = f"\\end{{{env}}}"
            end_idx = rest.find(end_tok)
            if end_idx != -1:
                out_lines.append(prefix + " " + rest[end_idx + len(end_tok) :])
            else:
                out_lines.append(prefix)
                active_env = env
        else:
            out_lines.append(clean)
    return "\n".join(out_lines)


def _extract_balanced(text: str, pos: int, open_ch: str, close_ch: str) -> tuple[str | None, int]:
    """提取平衡括号内容；若为方括号 [...]，内部嵌套 {...} 中的 ] 不提前闭合。"""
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


def _clean_tex_heading(raw: str) -> str:
    """递归解析平衡参数并清理 LaTeX 标题宏（正确处理嵌套 \\textbf/\\emph/\\texorpdfstring/\\LaTeX）。"""
    out: list[str] = []
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch == "\\":
            if i + 1 < n and raw[i + 1] in "&%_$#{}":
                out.append(raw[i + 1])
                i += 2
                continue
            if i + 1 < n and raw[i + 1] == "\\":
                out.append(" ")
                i += 2
                continue
            m = re.match(r"\\([A-Za-z]+)\*?", raw[i:])
            if m:
                cmd = m.group(1)
                idx = i + m.end()
                while idx < n and raw[idx].isspace():
                    idx += 1
                if cmd == "texorpdfstring":
                    first, after_first = _extract_balanced(raw, idx, "{", "}")
                    if first is not None:
                        while after_first < n and raw[after_first].isspace():
                            after_first += 1
                        second, after_second = _extract_balanced(raw, after_first, "{", "}")
                        if second is not None:
                            out.append(_clean_tex_heading(second))
                            i = after_second
                            continue
                if cmd == "cnum":
                    arg, after = _extract_balanced(raw, idx, "{", "}")
                    if arg is not None:
                        out.append(CNUM_MAP.get(arg.strip(), arg.strip()))
                        i = after
                        continue
                if cmd in UNWRAP_TEX_MACROS:
                    arg, after = _extract_balanced(raw, idx, "{", "}")
                    if arg is not None:
                        out.append(_clean_tex_heading(arg))
                        i = after
                        continue
                if cmd in DROP_TEX_MACROS:
                    if idx < n and raw[idx] == "[":
                        _, idx = _extract_balanced(raw, idx, "[", "]")
                        while idx < n and raw[idx].isspace():
                            idx += 1
                    _, after = _extract_balanced(raw, idx, "{", "}")
                    i = after if after > idx else idx
                    continue
                if cmd in SPECIAL_WORD_MACROS:
                    out.append(SPECIAL_WORD_MACROS[cmd])
                    i = idx
                    continue
                if cmd in {"quad", "qquad", "space", "enspace", "thinspace"}:
                    out.append(" ")
                    i = idx
                    continue
                i = idx
                continue
            i += 1
            continue
        if ch in "{}":
            i += 1
            continue
        if ch == "~":
            out.append(" ")
            i += 1
            continue
        if ch == "$":
            i += 1
            continue
        out.append(ch)
        i += 1
    s = "".join(out)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def _expand_tex_source(tex_path: Path, active_stack: set[Path] | None = None) -> tuple[str, list[str]]:
    """展开 \\input / \\include（支持有/无花括号与合法重复输入，按当前调用栈防循环引用）。"""
    if active_stack is None:
        active_stack = set()
    resolved = tex_path.resolve()
    if resolved in active_stack:
        return "", [f"{tex_path.name}（检测到循环引用）"]

    active_stack.add(resolved)
    try:
        cleaned = _strip_comments_and_verbatim(tex_path.read_text(encoding="utf-8", errors="replace"))
        missing_includes: list[str] = []

        def _replace_input(m: re.Match[str]) -> str:
            rel = (m.group(2) or m.group(3) or "").strip()
            if not rel:
                return ""
            cand = tex_path.parent / rel
            if not cand.is_file() and cand.suffix == "":
                cand_tex = tex_path.parent / f"{rel}.tex"
                if cand_tex.is_file():
                    cand = cand_tex
            if cand.is_file():
                child_text, child_missing = _expand_tex_source(cand, active_stack)
                missing_includes.extend(child_missing)
                return "\n" + child_text + "\n"
            missing_includes.append(rel)
            return ""

        expanded = TEX_INPUT_RE.sub(_replace_input, cleaned)
        return expanded, missing_includes
    finally:
        active_stack.discard(resolved)


def extract_md_headings(md_path: Path) -> list[tuple[int, str]]:
    """提取 Markdown 中 ## / ### / #### 标题并映射为 1/2/3 级大纲。"""
    headings: list[tuple[int, str]] = []
    in_fence = False
    for raw in md_path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = raw.strip()
        if re.match(r"^(?:```+|~~~+)", stripped):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = MD_HEADING_RE.match(stripped)
        if not m:
            continue
        level = len(m.group(1)) - 1  # ## -> 1, ### -> 2, #### -> 3
        title = _clean_md_heading(m.group(2))
        if title:
            headings.append((level, title))
    return headings


def extract_tex_headings(tex_path: Path) -> tuple[list[tuple[int, str]], list[str]]:
    """按文档顺序提取 LaTeX 编号章节及显式 \\addcontentsline/\\pdfbookmark 标题。"""
    text, diagnostics = _expand_tex_source(tex_path)
    doc_start = text.find(r"\begin{document}")
    if doc_start != -1:
        text = text[doc_start:]
    doc_end = text.find(r"\end{document}")
    if doc_end != -1:
        text = text[:doc_end]

    level_map = {"section": 1, "subsection": 2, "subsubsection": 3}
    events: list[tuple[int, int, str]] = []  # (offset, level, title)

    # 1. 编号章节（跳过星号章节，星号章节是否进书签完全由显式 \addcontentsline / \pdfbookmark 决定）
    pos = 0
    while True:
        m = TEX_SECTION_CMD_RE.search(text, pos)
        if not m:
            break
        cmd = m.group(1)
        is_starred = m.group(2) == "*"
        idx = m.end()
        while idx < len(text) and text[idx].isspace():
            idx += 1
        short_title: str | None = None
        if idx < len(text) and text[idx] == "[":
            short_title, idx = _extract_balanced(text, idx, "[", "]")
            while idx < len(text) and text[idx].isspace():
                idx += 1
        full_title, next_idx = _extract_balanced(text, idx, "{", "}")
        if full_title is None:
            diagnostics.append(f"无法解析 \\{cmd} 的花括号参数（偏移 {m.start()}）")
            pos = m.end()
            continue
        if not is_starred:
            chosen = short_title if short_title is not None else full_title
            title = _clean_tex_heading(chosen)
            if title:
                events.append((m.start(), level_map[cmd], title))
            else:
                diagnostics.append(f"\\{cmd}{{{chosen[:30]}}} 清理后标题为空，无法安全对账")
        pos = next_idx

    # 2. 显式 \addcontentsline{toc}{section|subsection|subsubsection}{Title}
    for m in TEX_ADDCONTENTS_RE.finditer(text):
        lvl = level_map[m.group(1)]
        title_raw, _ = _extract_balanced(text, m.end(), "{", "}")
        if title_raw is not None:
            title = _clean_tex_heading(title_raw)
            if title:
                events.append((m.start(), lvl, title))

    # 3. 显式 \pdfbookmark[level]{Title}{anchor}
    for m in TEX_PDFBOOKMARK_RE.finditer(text):
        lvl_raw = (m.group(1) or "1").strip()
        lvl = max(1, int(lvl_raw)) if re.match(r"^-?\d+$", lvl_raw) else 1
        title_raw, _ = _extract_balanced(text, m.end(), "{", "}")
        if title_raw is not None:
            title = _clean_tex_heading(title_raw)
            if title:
                events.append((m.start(), lvl, title))

    events.sort(key=lambda item: item[0])
    headings = [(lvl, title) for _, lvl, title in events]
    return headings, diagnostics


def extract_source_headings(
    md_path: Path | None = None,
    tex_path: Path | None = None,
) -> tuple[list[tuple[int, str]], list[str], bool]:
    """统一提取源稿章节标题，返回 (headings, diagnostics, is_tex)。"""
    if tex_path is not None:
        h, diag = extract_tex_headings(tex_path)
        return h, diag, True
    if md_path is not None:
        return extract_md_headings(md_path), [], False
    return [], [], False


def _parse_tex_sidecar_pages(tex_path: Path) -> list[tuple[int, str, int]]:
    """从同目录 .toc 文件解析章节与逻辑页码。"""
    toc_file = tex_path.with_suffix(".toc")
    entries: list[tuple[int, str, int]] = []
    if toc_file.is_file():
        level_map = {"section": 1, "subsection": 2, "subsubsection": 3}
        raw = toc_file.read_text(encoding="utf-8", errors="replace")
        pos = 0
        while True:
            idx = raw.find(r"\contentsline", pos)
            if idx == -1:
                break
            cur = idx + len(r"\contentsline")
            while cur < len(raw) and raw[cur].isspace():
                cur += 1
            kind, cur = _extract_balanced(raw, cur, "{", "}")
            if kind is None:
                pos = idx + 1
                continue
            while cur < len(raw) and raw[cur].isspace():
                cur += 1
            title_raw, cur = _extract_balanced(raw, cur, "{", "}")
            if title_raw is None:
                pos = idx + 1
                continue
            while cur < len(raw) and raw[cur].isspace():
                cur += 1
            page_raw, cur = _extract_balanced(raw, cur, "{", "}")
            pos = cur
            if kind.strip() in level_map and page_raw and page_raw.strip().isdigit():
                cleaned = re.sub(r"\\numberline\s*\{[^{}]*\}", "", title_raw)
                entries.append((level_map[kind.strip()], _clean_tex_heading(cleaned), int(page_raw.strip())))
    return entries


def _is_toc_like_line(line_text: str) -> bool:
    """识别内嵌目录行（如 'Methods ........ 2'），避免注入时误锚定到目录页。"""
    s = line_text.strip()
    if TOC_DOT_LEADER_RE.search(s):
        return True
    if re.search(r"\s{3,}\d+\s*$", s):
        return True
    return False


def _line_matches_heading_exact(
    line_text: str,
    exp_norm: str,
    *,
    exp_ends_sentence: bool = False,
    allow_strip_line: bool = True,
) -> bool:
    """严格判断独立标题行（拒绝正文句 'Methods vary.'、句末带句号的 'Methods.' 与目录点线行）。"""
    s = line_text.strip()
    if not s or not exp_norm or _is_toc_like_line(s):
        return False
    if not exp_ends_sentence and s.endswith((".", "。", ";", "；")):
        return False
    if _norm_for_match(s) == exp_norm:
        return True
    if allow_strip_line and _norm_for_match(_strip_single_bookmark_prefix(s)) == exp_norm:
        return True
    return False


def _extract_body_lines_excluding_headers(
    doc: pymupdf.Document,
    expected_title_counts: dict[str, int] | None = None,
) -> list[list[str]]:
    """按页提取文本行，结合页眉带纵坐标一致性与出现频次剔除跨页运行页眉/页脚，避免误删同名正文首行标题。"""
    exp_counts = expected_title_counts or {}
    margin_hits: dict[tuple[str, str], list[tuple[int, float]]] = {}
    body_norms: set[str] = set()
    page_line_items: list[list[tuple[str, float]]] = []
    for pidx, page in enumerate(doc):
        ph = float(page.rect.height)
        top_lim = ph * 0.11  # Letter ~87pt / A4 ~92pt，覆盖 60pt 等常见页眉带
        bot_lim = ph * 0.90
        items: list[tuple[str, float]] = []
        d = page.get_text("dict")
        for blk in d.get("blocks", []):
            if blk.get("type") != 0:
                continue
            for ln in blk.get("lines", []):
                txt = "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
                y0 = float(ln.get("bbox", [0, 0, 0, 0])[1])
                if txt:
                    items.append((txt, y0))
                    raw_key = re.sub(r"\s+", " ", txt).strip()
                    k = _norm_for_match(txt)
                    if not raw_key:
                        continue
                    if y0 < top_lim:
                        margin_hits.setdefault(("top", raw_key), []).append((pidx, y0))
                    elif y0 > bot_lim:
                        margin_hits.setdefault(("bot", raw_key), []).append((pidx, y0))
                    elif k:
                        body_norms.add(k)
        page_line_items.append(items)

    # 跨 >=2 页且精确原文本一致、纵坐标漂移 <= 8 pt 的边缘重复行确认为运行页眉/页脚
    running_margin_keys: set[tuple[str, str]] = set()
    for (band, raw_key), occs in margin_hits.items():
        distinct_pages = {p for p, _ in occs}
        if len(distinct_pages) >= 2:
            ys = [y for _, y in occs]
            if max(ys) - min(ys) <= 8.0 + 1e-3:
                k = _norm_for_match(raw_key)
                exp_n = exp_counts.get(k, 0)
                if len(distinct_pages) > exp_n or k in body_norms or band == "bot":
                    running_margin_keys.add((band, raw_key))

    cleaned_pages: list[list[str]] = []
    for page, items in zip(doc, page_line_items):
        ph = float(page.rect.height)
        top_lim = ph * 0.11
        bot_lim = ph * 0.90
        kept: list[str] = []
        for txt, y0 in items:
            raw_key = re.sub(r"\s+", " ", txt).strip()
            if y0 < top_lim and ("top", raw_key) in running_margin_keys:
                continue
            if y0 > bot_lim and ("bot", raw_key) in running_margin_keys:
                continue
            kept.append(txt)
        cleaned_pages.append(kept)
    return cleaned_pages


def _find_heading_on_page(
    page_lines: Sequence[str],
    exp_norm: str,
    *,
    exp_ends_sentence: bool = False,
    start_line: int = 0,
    allow_alt_norm: str | None = None,
) -> int | None:
    """在指定页从 start_line 开始查找严格匹配的独立标题行（或相邻两行折行后全文一致），返回消费后的下一行号。"""
    targets = [exp_norm] + ([allow_alt_norm] if allow_alt_norm and allow_alt_norm != exp_norm else [])
    for idx in range(start_line, len(page_lines)):
        ln = page_lines[idx]
        if any(_line_matches_heading_exact(ln, t, exp_ends_sentence=exp_ends_sentence) for t in targets):
            return idx + 1
        if idx + 1 < len(page_lines) and not _is_toc_like_line(ln) and not _is_toc_like_line(page_lines[idx + 1]):
            joined = ln.strip() + " " + page_lines[idx + 1].strip()
            if any(_line_matches_heading_exact(joined, t, exp_ends_sentence=exp_ends_sentence) for t in targets):
                return idx + 2
    return None


def _detect_inline_toc_pages(page_texts: Sequence[str], scan_limit: int = 4) -> set[int]:
    """标记包含内嵌目录（目录 / Contents）的前置页索引，防止标题搜索或过期 .toc 误落目录页。"""
    toc_pages: set[int] = set()
    limit = min(len(page_texts), max(1, scan_limit))
    for pidx in range(limit):
        if INLINE_TOC_TITLE_RE.search(page_texts[pidx]):
            toc_pages.add(pidx)
    return toc_pages


def build_toc_strict(
    doc: pymupdf.Document,
    headings: Sequence[tuple[int, str]],
    *,
    tex_path: Path | None = None,
    is_tex: bool = False,
) -> tuple[list[list[object]], list[str]]:
    """以 (page_index, line_index) 唯一消费游标严格定位每个标题；.toc 与全文搜索共用目录页/页眉过滤，任何失配或歧义均报错。"""
    page_texts = [page.get_text("text") for page in doc]
    expected_title_counts: dict[str, int] = {}
    for _, h_title in headings:
        k = _norm_for_match(h_title)
        if k:
            expected_title_counts[k] = expected_title_counts.get(k, 0) + 1
    page_lines_list = _extract_body_lines_excluding_headers(doc, expected_title_counts=expected_title_counts)
    toc_skip_pages = _detect_inline_toc_pages(page_texts)

    sidecar_entries = _parse_tex_sidecar_pages(tex_path) if tex_path is not None else []
    sidecar_cursor = 0

    toc: list[list[object]] = []
    errors: list[str] = []
    cur_page = 0
    cur_line = 0
    prev_level = 0

    for raw_level, title in headings:
        level = 1 if prev_level == 0 else min(raw_level, prev_level + 1)
        exp_norm = _norm_for_match(title)
        exp_ends_sentence = title.strip().endswith((".", "。", ";", "；"))
        alt_norm = None if is_tex else _norm_for_match(_strip_single_bookmark_prefix(title))

        # 若 .toc 提供页码，必须同时校验：未越界、未倒退、非目录页，且对应页存在真实独立标题行
        sidecar_page: int | None = None
        for k in range(sidecar_cursor, len(sidecar_entries)):
            s_lvl, s_title, s_pno = sidecar_entries[k]
            if s_lvl == raw_level and _norm_for_match(s_title) == exp_norm:
                sidecar_cursor = k + 1
                if s_pno < 1 or s_pno > len(doc):
                    errors.append(f".toc 中「{title}」指向越界页码 {s_pno}")
                    return [], errors
                if s_pno - 1 < cur_page:
                    errors.append(f".toc 中「{title}」页码（第 {s_pno} 页）倒退于前一条（第 {cur_page + 1} 页）")
                    return [], errors
                sidecar_page = s_pno
                break

        found_pidx: int | None = None
        found_next_line: int | None = None

        if sidecar_page is not None:
            cand_pidx = sidecar_page - 1
            if cand_pidx in toc_skip_pages and exp_norm not in {"摘要", "abstract"}:
                errors.append(f".toc 将「{title}」指向内嵌目录页（第 {sidecar_page} 页），疑似 .toc 已过期，拒绝注入")
                return [], errors
            start_ln = cur_line if cand_pidx == cur_page else 0
            nxt = _find_heading_on_page(
                page_lines_list[cand_pidx],
                exp_norm,
                exp_ends_sentence=exp_ends_sentence,
                start_line=start_ln,
                allow_alt_norm=alt_norm,
            )
            if nxt is not None:
                found_pidx = cand_pidx
                found_next_line = nxt
            else:
                errors.append(f".toc 声明「{title}」在第 {sidecar_page} 页，但该页未找到对应独立标题行（可能 .toc 已过期）")
                return [], errors
        else:
            for pidx in range(cur_page, len(page_lines_list)):
                if pidx in toc_skip_pages and exp_norm not in {"摘要", "abstract"}:
                    continue
                start_ln = cur_line if pidx == cur_page else 0
                nxt = _find_heading_on_page(
                    page_lines_list[pidx],
                    exp_norm,
                    exp_ends_sentence=exp_ends_sentence,
                    start_line=start_ln,
                    allow_alt_norm=alt_norm,
                )
                if nxt is not None:
                    found_pidx = pidx
                    found_next_line = nxt
                    break

        if found_pidx is None or found_next_line is None:
            errors.append(f"未能在 PDF 独立标题行中按顺序唯一定位「{title}」")
            continue

        cur_page = found_pidx
        cur_line = found_next_line
        toc.append([level, title, found_pidx + 1])
        prev_level = level

    return toc, errors


def check_pdf_toc(
    pdf_path: Path,
    *,
    md_path: Path | None = None,
    tex_path: Path | None = None,
    require_inline_toc: bool,
    front_pages: int = 4,
) -> tuple[list[str], list[str]]:
    """严格校验 PDF 侧边栏书签大纲（层级、父章节归属、顺序、消费唯一性、页码单调性）与可选内嵌目录。"""
    errors: list[str] = []
    warnings: list[str] = []

    with pymupdf.open(pdf_path) as doc:
        page_count = len(doc)
        if page_count == 0:
            return ["PDF 为空（0 页）。"], []

        toc = doc.get_toc()
        # 1. 侧边栏书签大纲硬校验
        if not toc:
            errors.append("PDF 缺少侧边栏书签大纲（doc.get_toc() 为空），阅读器无法展开目录导航。")
        else:
            prev_page = 1
            prev_level = 0
            for idx, entry in enumerate(toc, start=1):
                lvl, title, pno = int(entry[0]), str(entry[1]).strip(), int(entry[2])
                if not title:
                    errors.append(f"书签第 {idx} 条标题为空。")
                if pno < 1 or pno > page_count:
                    errors.append(f"书签第 {idx} 条「{title}」指向非法页码 {pno}（总页数 {page_count}）。")
                elif pno < prev_page:
                    errors.append(f"书签第 {idx} 条「{title}」页码（第 {pno} 页）倒退于前一条（第 {prev_page} 页）。")
                if prev_level == 0 and lvl != 1:
                    errors.append(f"书签首条层级为 {lvl}（应从 1 级开始）。")
                elif prev_level > 0 and lvl > prev_level + 1:
                    errors.append(f"书签第 {idx} 条「{title}」层级跳级（{prev_level} → {lvl}）。")
                prev_page = max(prev_page, pno)
                prev_level = lvl

            if md_path is not None or tex_path is not None:
                src_headings, diagnostics, is_tex = extract_source_headings(md_path=md_path, tex_path=tex_path)
                for diag in diagnostics:
                    errors.append(f"源稿解析告警：{diag}")

                expected_l12 = [(lvl, title) for lvl, title in src_headings if lvl <= 2]
                if not expected_l12:
                    errors.append("未能从指定源稿中提取到任何一/二级章节标题，无法完成书签完整性对账。")
                else:
                    # 为 PDF 书签建立父一级章节归属（parent_l1_idx）
                    toc_parsed: list[tuple[int, str, str, int | None]] = []
                    cur_toc_l1: int | None = None
                    for idx, e in enumerate(toc):
                        lvl = int(e[0])
                        raw_t = str(e[1]).strip()
                        if lvl == 1:
                            cur_toc_l1 = idx
                        toc_parsed.append(
                            (
                                lvl,
                                _norm_for_match(raw_t),
                                _norm_for_match(_strip_single_bookmark_prefix(raw_t)),
                                cur_toc_l1 if lvl >= 2 else None,
                            )
                        )

                    toc_pos = 0
                    active_parent_toc_idx: int | None = None
                    mismatches: list[str] = []

                    for exp_lvl, exp_title in expected_l12:
                        exp_full = _norm_for_match(exp_title)
                        # TeX 源标题绝不剥离前缀（保留 "A Survey"、"8 GPUs" 语义）；仅 MD 源允许一次去节号
                        exp_alt = None if is_tex else _norm_for_match(_strip_single_bookmark_prefix(exp_title))

                        matched_idx: int | None = None
                        for k in range(toc_pos, len(toc_parsed)):
                            t_lvl, t_full, t_stripped, t_parent_l1 = toc_parsed[k]
                            if t_lvl != exp_lvl:
                                continue
                            # 关键：二级标题必须归属当前已匹配的父一级章节（阻止挂到错误父章节漏报）
                            if exp_lvl == 2 and active_parent_toc_idx is not None and t_parent_l1 != active_parent_toc_idx:
                                continue
                            title_ok = (t_full == exp_full) or (t_stripped == exp_full)
                            if not title_ok and exp_alt is not None:
                                title_ok = (t_full == exp_alt) or (t_stripped == exp_alt)
                            if title_ok:
                                matched_idx = k
                                break

                        if matched_idx is not None:
                            toc_pos = matched_idx + 1
                            if exp_lvl == 1:
                                active_parent_toc_idx = matched_idx
                        else:
                            mismatches.append(f"L{exp_lvl}:{exp_title}")
                            if exp_lvl == 1:
                                active_parent_toc_idx = None

                    if mismatches:
                        sample = "、".join(mismatches[:5])
                        suffix = f" 等共 {len(mismatches)} 项" if len(mismatches) > 5 else ""
                        errors.append(
                            f"PDF 侧边栏书签与源稿一/二级章节树不匹配（缺失、父章节错挂、层级错误、顺序颠倒或重名不足）：{sample}{suffix}。"
                        )

        # 2. 文档内嵌可点击目录校验（仅校验内嵌目录页自身区域内的 LINK_GOTO，禁止正文页无关链接掩盖零链接目录）
        if require_inline_toc:
            scan_limit = min(page_count, max(1, front_pages))
            found_toc_page: int | None = None
            toc_title_y: float = 0.0
            for pidx in range(scan_limit):
                page = doc[pidx]
                txt = page.get_text("text")
                if INLINE_TOC_TITLE_RE.search(txt):
                    found_toc_page = pidx + 1
                    # 定位“目录 / Contents”标题纵坐标，仅统计目录页内位于其下方的跳转链接
                    for blk in page.get_text("dict").get("blocks", []):
                        if blk.get("type") != 0:
                            continue
                        for ln in blk.get("lines", []):
                            ltxt = "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
                            if re.fullmatch(r"(?:目\s*录|文章目录|内容目录|Table\s+of\s+Contents|Contents)", ltxt, re.IGNORECASE):
                                toc_title_y = float(ln.get("bbox", [0, 0, 0, 0])[1])
                                break
                    break

            valid_goto_links = 0
            if found_toc_page is not None:
                toc_pidx = found_toc_page - 1
                # 构建期望目录项标题集合（优先取源稿标题，否则取 PDF 书签标题）
                expected_toc_targets: list[tuple[str, int | None]] = []
                if md_path is not None or tex_path is not None:
                    sh_all, _, _ = extract_source_headings(md_path=md_path, tex_path=tex_path)
                    for lv, t in sh_all:
                        if lv <= 2:
                            expected_toc_targets.append((_norm_for_match(_strip_single_bookmark_prefix(t)), None))
                for e in toc:
                    t_str = str(e[1]).strip()
                    p_int = int(e[2])
                    expected_toc_targets.append((_norm_for_match(_strip_single_bookmark_prefix(t_str)), p_int))
                expected_norms = {t for t, _ in expected_toc_targets if t}

                def _link_matches_toc_entry(clip_txt: str, target_page_1idx: int) -> bool:
                    s = re.sub(r"\s+", " ", clip_txt).strip()
                    if not s:
                        return False
                    # 剥离目录项末尾的点线和页码，再比对真实章节标题
                    s_no_tail = re.sub(r"(?:[\.\s·…]{2,}\d+|\s+\d+)\s*$", "", s).strip()
                    n_raw = _norm_for_match(s_no_tail)
                    n_strip = _norm_for_match(_strip_single_bookmark_prefix(s_no_tail))
                    if n_raw in expected_norms or n_strip in expected_norms:
                        return True
                    # 允许无源稿/简写目录页中带点线且尾部页码与跳转目标一致的真实目录条目
                    m_leader = re.search(r"(?:\.{3,}|…{2,}|·{3,})\s*(\d+)\s*$", s)
                    if m_leader and int(m_leader.group(1)) == target_page_1idx:
                        return True
                    return False

                def _find_body_start_y(page: pymupdf.Page, min_y: float) -> float:
                    limit_y = float(page.rect.height)
                    for blk in page.get_text("dict").get("blocks", []):
                        if blk.get("type") != 0:
                            continue
                        for ln in blk.get("lines", []):
                            y0 = float(ln.get("bbox", [0, 0, 0, 0])[1])
                            if y0 <= min_y:
                                continue
                            ltxt = "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
                            if not ltxt or _is_toc_like_line(ltxt):
                                continue
                            n_ltxt = _norm_for_match(_strip_single_bookmark_prefix(ltxt))
                            if re.fullmatch(
                                r"(?:preface|foreword|前言|序言|1\s+introduction|一、引言|1\s+引言)",
                                ltxt,
                                re.IGNORECASE,
                            ) or (n_ltxt in expected_norms and n_ltxt not in {"摘要", "abstract"}):
                                limit_y = min(limit_y, y0)
                                break
                    return limit_y

                toc_bottom_y = _find_body_start_y(doc[toc_pidx], toc_title_y + 2.0)

                # 仅在目录页自身及目录续页的正文起始边界之前统计真实目录项链接
                toc_scan_pages: list[tuple[int, float, float]] = [(toc_pidx, toc_title_y, toc_bottom_y)]
                if toc_pidx + 1 < page_count and toc_bottom_y >= float(doc[toc_pidx].rect.height) - 1.0:
                    nxt_page = doc[toc_pidx + 1]
                    nxt_body_y = _find_body_start_y(nxt_page, -1.0)
                    # 仅统计续页中位于正文起始边界之前的目录点线行
                    pre_body_toc_lines = 0
                    for blk in nxt_page.get_text("dict").get("blocks", []):
                        if blk.get("type") != 0:
                            continue
                        for ln in blk.get("lines", []):
                            y0 = float(ln.get("bbox", [0, 0, 0, 0])[1])
                            if y0 >= nxt_body_y:
                                continue
                            ltxt = "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
                            if _is_toc_like_line(ltxt):
                                pre_body_toc_lines += 1
                    if pre_body_toc_lines >= 2:
                        toc_scan_pages.append((toc_pidx + 1, 0.0, nxt_body_y))

                for pidx, min_y, max_y in toc_scan_pages:
                    page = doc[pidx]
                    for lk in page.get_links():
                        if lk.get("kind") != pymupdf.LINK_GOTO:
                            continue
                        tp = lk.get("page")
                        rect = lk.get("from")
                        if not (isinstance(tp, int) and 0 <= tp < page_count):
                            continue
                        if rect is None:
                            continue
                        if float(rect.y1) < min_y or float(rect.y0) >= max_y:
                            continue
                        clip_txt = page.get_text("text", clip=rect).strip()
                        if _link_matches_toc_entry(clip_txt, tp + 1):
                            valid_goto_links += 1

            if found_toc_page is None:
                errors.append(
                    f"前 {scan_limit} 页未检测到文档内嵌目录（标题「目录 / Contents」）；"
                    "单栏论文/中文长文 PDF 须在摘要后、正文前提供内嵌可点击目录（双栏投稿模板禁用目录页时请显式传入 --no-inline-toc）。"
                )
            elif valid_goto_links == 0:
                errors.append(
                    f"第 {found_toc_page} 页检测到内嵌目录标题，但目录页内有效内部跳转链接为 0（不可点击），未达到可点击目录门禁。"
                )
            else:
                min_expected = 2
                if md_path is not None or tex_path is not None:
                    sh, _, _ = extract_source_headings(md_path=md_path, tex_path=tex_path)
                    l1_body = [t for lv, t in sh if lv == 1 and _norm_for_match(t) not in {"摘要", "abstract"}]
                    if l1_body:
                        min_expected = len(l1_body)
                if valid_goto_links < min_expected:
                    warnings.append(
                        f"第 {found_toc_page} 页内嵌目录有效跳转链接共 {valid_goto_links} 个（少于预期一级正文节数 {min_expected}），请核查是否遗漏点击链接。"
                    )

    return errors, warnings


def inject_outline(
    pdf_path: Path,
    *,
    md_path: Path | None = None,
    tex_path: Path | None = None,
    out_path: Path | None = None,
    require_inline_toc: bool = False,
    front_pages: int = 4,
) -> int:
    """安全注入侧边栏书签：在临时 PDF 上完成全部完整校验通过后才原子替换，任何失败原件零改动。"""
    headings, diagnostics, is_tex = extract_source_headings(md_path=md_path, tex_path=tex_path)
    src_desc = tex_path or md_path
    if diagnostics:
        print(f"错误：源稿解析异常（{'; '.join(diagnostics)}），已中止注入并保留原文件不变。", file=sys.stderr)
        return 2
    if not headings:
        print(f"错误：未在 {src_desc} 中提取到任何章节标题，已中止注入并保留原文件不变。", file=sys.stderr)
        return 2

    target = out_path if out_path is not None else pdf_path
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".toc_tmp_", suffix=".pdf", dir=str(target.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)

    try:
        with pymupdf.open(pdf_path) as doc:
            toc, build_errors = build_toc_strict(doc, headings, tex_path=tex_path, is_tex=is_tex)
            if build_errors:
                print(
                    f"错误：{'；'.join(build_errors[:4])}。为防写入错误页码，已中止注入并保留原文件不变。",
                    file=sys.stderr,
                )
                return 2
            doc.set_toc(toc)
            doc.save(tmp_path, deflate=True, garbage=3)

        # 关键：在原子替换前对临时文件执行完整重开校验，失败绝不覆盖原文件
        verify_errors, _ = check_pdf_toc(
            tmp_path,
            md_path=md_path,
            tex_path=tex_path,
            require_inline_toc=require_inline_toc,
            front_pages=front_pages,
        )
        if verify_errors:
            print(
                f"错误：注入后临时文件复检未通过（{'；'.join(verify_errors[:3])}），已中止替换并保留原文件不变。",
                file=sys.stderr,
            )
            return 1

        os.replace(tmp_path, target)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)

    print(f"已安全写入并验证 {len(toc)} 条多级 PDF 书签大纲至：{target}")
    return 0


def _make_mem_pdf(path: Path, pages_text: Sequence[str], toc: Sequence[Sequence[object]] | None = None) -> None:
    doc = pymupdf.open()
    for txt in pages_text:
        p = doc.new_page()
        y = 72
        for ln in txt.splitlines():
            p.insert_text((72, y), ln, fontname="helv")
            y += 16
    if toc is not None:
        doc.set_toc(list(toc))
    doc.save(path)
    doc.close()


def run_selftest() -> int:
    """全面自测：覆盖全部红队对抗反例（标题语义保留、父章节树、安全注入原件保护、LaTeX 解析与零链接目录拦截）。"""
    with tempfile.TemporaryDirectory(prefix="check_pdf_toc_test_") as td:
        tmp = Path(td)

        # 1. 基础 Markdown 正向与单栏零链接目录拦截
        md_file = tmp / "sample.md"
        md_file.write_text(
            "# Demo\n\n## Abstract\nText.\n\n## 1 Introduction\nBody.\n\n### 1.1 Motivation\nBody.\n\n## 2 Conclusion\nEnd.\n",
            encoding="utf-8",
        )
        bare_pdf = tmp / "bare.pdf"
        _make_mem_pdf(bare_pdf, ["Abstract\nIntro text", "1 Introduction\n1.1 Motivation", "2 Conclusion"])
        errs_bare, _ = check_pdf_toc(bare_pdf, md_path=None, require_inline_toc=True)
        if len(errs_bare) < 2:
            print(f"自测失败：无目录裸 PDF 未同时检出书签与内嵌目录缺失：{errs_bare}", file=sys.stderr)
            return 1

        # 单栏有 Contents 标题但零 LINK_GOTO 必须判为严重错误（即使第 2 页正文有无关内部链接也不得掩盖）
        nolink_pdf = tmp / "nolink.pdf"
        doc_nl = pymupdf.open()
        doc_nl.new_page()
        doc_nl.new_page()
        doc_nl.new_page()
        doc_nl[0].insert_text((72, 72), "Contents", fontname="helv")
        doc_nl[0].insert_text((72, 92), "1 Introduction .... 2", fontname="helv")
        doc_nl[1].insert_text((72, 72), "1 Introduction", fontname="helv")
        doc_nl[1].insert_text((72, 92), "See Appendix", fontname="helv")
        doc_nl[1].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(72, 80, 180, 96), "page": 2})
        doc_nl[2].insert_text((72, 72), "2 Conclusion", fontname="helv")
        doc_nl.set_toc([[1, "Abstract", 1], [1, "1 Introduction", 2], [2, "1.1 Motivation", 2], [1, "2 Conclusion", 3]])
        doc_nl.save(nolink_pdf)
        doc_nl.close()
        errs_nolink, _ = check_pdf_toc(nolink_pdf, md_path=md_file, require_inline_toc=True)
        if not errs_nolink:
            print("自测失败：正文页无关链接掩盖了零链接内嵌目录。", file=sys.stderr)
            return 1

        # 同页目录下方 Preface 含两个无关链接，也不得掩盖零链接目录
        preface_pdf = tmp / "preface_nolink.pdf"
        doc_pf = pymupdf.open()
        doc_pf.new_page()
        doc_pf.new_page()
        doc_pf[0].insert_text((72, 72), "Contents", fontname="helv")
        doc_pf[0].insert_text((72, 92), "1 Introduction .... 2", fontname="helv")
        doc_pf[0].insert_text((72, 132), "Preface", fontname="helv")
        doc_pf[0].insert_text((72, 152), "See Figure 1", fontname="helv")
        doc_pf[0].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(72, 140, 180, 156), "page": 1})
        doc_pf[0].insert_text((72, 172), "See Table 2", fontname="helv")
        doc_pf[0].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(72, 160, 180, 176), "page": 1})
        doc_pf[1].insert_text((72, 72), "1 Introduction", fontname="helv")
        doc_pf.set_toc([[1, "Abstract", 1], [1, "1 Introduction", 2], [2, "1.1 Motivation", 2], [1, "2 Conclusion", 2]])
        doc_pf.save(preface_pdf)
        doc_pf.close()
        if not check_pdf_toc(preface_pdf, md_path=md_file, require_inline_toc=True)[0]:
            print("自测失败：同页目录下方 Preface 无关链接掩盖了零链接目录。", file=sys.stderr)
            return 1

        # 第 2 页正文以 "1 Introduction" 开头后含可点击 "Figure 1 .... 2" / "Table 2 .... 3" 也不得掩盖第 1 页零链接目录
        p2_body_pdf = tmp / "p2_body_dot.pdf"
        doc_p2 = pymupdf.open()
        doc_p2.new_page()
        doc_p2.new_page()
        doc_p2.new_page()
        doc_p2[0].insert_text((72, 72), "Contents", fontname="helv")
        doc_p2[0].insert_text((72, 92), "1 Introduction .... 2", fontname="helv")
        doc_p2[1].insert_text((72, 72), "1 Introduction", fontname="helv")
        doc_p2[1].insert_text((72, 96), "Figure 1 .... 2", fontname="helv")
        doc_p2[1].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(72, 84, 220, 100), "page": 1})
        doc_p2[1].insert_text((72, 116), "Table 2 .... 3", fontname="helv")
        doc_p2[1].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(72, 104, 220, 120), "page": 2})
        doc_p2[2].insert_text((72, 72), "2 Conclusion", fontname="helv")
        doc_p2.set_toc([[1, "Abstract", 1], [1, "1 Introduction", 2], [2, "1.1 Motivation", 2], [1, "2 Conclusion", 3]])
        doc_p2.save(p2_body_pdf)
        doc_p2.close()
        if not check_pdf_toc(p2_body_pdf, md_path=md_file, require_inline_toc=True)[0]:
            print("自测失败：第 2 页正文点线链接掩盖了第 1 页零链接目录。", file=sys.stderr)
            return 1

        # 2. P0-2 语义保留（含空格范围/比例/负号）、罗马节号、父章节归属与顺序/重名严格校验
        p_chk = tmp / "p02.pdf"
        cases_reject = [
            ("\\section{A Survey}", [[1, "1 Survey", 1]], "误删冠词 A"),
            ("\\section{8 GPUs}", [[1, "1 64 GPUs", 1]], "误删数字 8"),
            ("\\section{Version 1.2}", [[1, "1 Version 12", 1]], "误删小数点"),
            ("\\section{Latency 1–2 ms}", [[1, "1 Latency 12 ms", 1]], "误删数值范围符"),
            ("\\section{Latency 1 – 2 ms}", [[1, "1 Latency 12 ms", 1]], "误删带空格范围符"),
            ("\\section{Gain $- 1.5$}", [[1, "1 Gain 1.5", 1]], "误删带空格负号"),
            ("\\section{Accuracy 1:2}", [[1, "1 Accuracy 12", 1]], "误删数值比例冒号"),
            ("\\section{Accuracy 1 : 2}", [[1, "1 Accuracy 12", 1]], "误删带空格比例冒号"),
            ("\\section{Alpha}\\subsection{Methods}\\section{Beta}", [[1, "1 Alpha", 1], [1, "2 Other", 1], [2, "2.1 Methods", 1], [1, "3 Beta", 1]], "父章节错挂"),
            ("\\section{方法}\\subsection{实验方法}", [[1, "1 实验方法", 1]], "子串漏报"),
            ("\\section{概述}\\appendix\\section{概述}", [[1, "1 概述", 1]], "重名仅 1 条"),
            ("\\section{甲}\\section{乙}", [[1, "2 乙", 1], [1, "1 甲", 1]], "同页顺序颠倒"),
            ("\\section{甲}\\section{乙}", [[1, "1 甲", 2], [1, "2 乙", 1]], "页码倒退"),
        ]
        for idx_c, (tex_body, toc_entries, desc) in enumerate(cases_reject):
            tf = tmp / f"rej_{idx_c}.tex"
            tf.write_text(f"\\begin{{document}}\n{tex_body}\n\\end{{document}}\n", encoding="utf-8")
            _make_mem_pdf(p_chk, ["p1", "p2"], toc_entries)
            errs, _ = check_pdf_toc(p_chk, tex_path=tf, require_inline_toc=False)
            if not errs:
                print(f"自测失败：反例「{desc}」未被拦截。", file=sys.stderr)
                return 1

        # 合法罗马节号 II. Introduction 必须通过
        tf_roman = tmp / "roman.tex"
        tf_roman.write_text("\\begin{document}\n\\section{Introduction}\n\\end{document}\n", encoding="utf-8")
        _make_mem_pdf(p_chk, ["II. Introduction"], [[1, "II. Introduction", 1]])
        if check_pdf_toc(p_chk, tex_path=tf_roman, require_inline_toc=False)[0]:
            print("自测失败：合法罗马节号 II. Introduction 被误拒。", file=sys.stderr)
            return 1

        # 3. P0-3 安全注入反例（前缀正文句、目录点线、重复标题消耗、过期 .toc、倒退 .toc 保留原件）
        # 3a. "Methods vary." 与目录点线不得误匹配，真实标题在第 2 页
        m_pdf = tmp / "methods.pdf"
        _make_mem_pdf(m_pdf, ["Contents\nMethods ........ 2\nMethods vary.", "Methods\nDetails."])
        m_tex = tmp / "methods.tex"
        m_tex.write_text("\\begin{document}\n\\section{Methods}\n\\end{document}\n", encoding="utf-8")
        out_m = tmp / "methods_out.pdf"
        if inject_outline(m_pdf, tex_path=m_tex, out_path=out_m) != 0:
            print("自测失败：合法 Methods 注入失败。", file=sys.stderr)
            return 1
        with pymupdf.open(out_m) as dm:
            if dm.get_toc() != [[1, "Methods", 2]]:
                print(f"自测失败：Methods 错指页码：{dm.get_toc()}", file=sys.stderr)
                return 1

        # 3b. 同名标题在 1、2 页分别出现 -> [1, 2]；若 PDF 仅出现一次 -> 必须拒绝
        dup2_tex = tmp / "dup2.tex"
        dup2_tex.write_text("\\begin{document}\n\\section{Notes}\n\\section{Notes}\n\\end{document}\n", encoding="utf-8")
        dup2_ok = tmp / "dup2_ok.pdf"
        _make_mem_pdf(dup2_ok, ["Notes\nA", "Notes\nB"])
        dup2_out = tmp / "dup2_out.pdf"
        if inject_outline(dup2_ok, tex_path=dup2_tex, out_path=dup2_out) != 0:
            print("自测失败：双同名标题注入失败。", file=sys.stderr)
            return 1
        with pymupdf.open(dup2_out) as dd:
            if dd.get_toc() != [[1, "Notes", 1], [1, "Notes", 2]]:
                print(f"自测失败：双同名标题未按序定位 [1, 2]：{dd.get_toc()}", file=sys.stderr)
                return 1

        dup2_one = tmp / "dup2_one.pdf"
        _make_mem_pdf(dup2_one, ["Notes\nOnly one", "Other"])
        orig_one = dup2_one.read_bytes()
        if inject_outline(dup2_one, tex_path=dup2_tex) == 0 or dup2_one.read_bytes() != orig_one:
            print("自测失败：PDF 缺少第二个同名标题时未拒绝或修改了原件。", file=sys.stderr)
            return 1

        # 3c. 过期 .toc 指向目录页（即便目录页有折行 "Methods\n2"）与倒退 .toc 均须拒绝且原件字节不变
        toc_bypass_pdf = tmp / "toc_bypass.pdf"
        _make_mem_pdf(toc_bypass_pdf, ["Contents\nMethods\n2", "1 Methods\nActual body"])
        toc_bypass_tex = tmp / "toc_bypass.tex"
        toc_bypass_tex.write_text("\\begin{document}\n\\section{Methods}\n\\end{document}\n", encoding="utf-8")
        (tmp / "toc_bypass.toc").write_text("\\contentsline {section}{\\numberline {1}Methods}{1}{}\n", encoding="utf-8")
        orig_tb = toc_bypass_pdf.read_bytes()
        if inject_outline(toc_bypass_pdf, tex_path=toc_bypass_tex) == 0 or toc_bypass_pdf.read_bytes() != orig_tb:
            print("自测失败：过期 .toc 绕过目录页过滤或修改了原 PDF。", file=sys.stderr)
            return 1

        # 3d. 正文独立句 "Methods." 不得抢先匹配真实标题 "Methods"
        dot_pdf = tmp / "dot_prose.pdf"
        _make_mem_pdf(dot_pdf, ["Methods.\nIntro paragraph", "Methods\nReal section"])
        dot_tex = tmp / "dot_prose.tex"
        dot_tex.write_text("\\begin{document}\n\\section{Methods}\n\\end{document}\n", encoding="utf-8")
        dot_out = tmp / "dot_out.pdf"
        if inject_outline(dot_pdf, tex_path=dot_tex, out_path=dot_out) != 0:
            print("自测失败：dot_prose 注入失败。", file=sys.stderr)
            return 1
        with pymupdf.open(dot_out) as ddot:
            if ddot.get_toc() != [[1, "Methods", 2]]:
                print(f"自测失败：独立句 'Methods.' 抢先匹配：{ddot.get_toc()}", file=sys.stderr)
                return 1

        stale_tex = tmp / "stale.tex"
        stale_tex.write_text("\\begin{document}\n\\section{Alpha}\n\\section{Beta}\n\\end{document}\n", encoding="utf-8")
        (tmp / "stale.toc").write_text(
            "\\contentsline {section}{\\numberline {1}Alpha}{2}{}\n"
            "\\contentsline {section}{\\numberline {2}Beta}{1}{}\n",
            encoding="utf-8",
        )
        stale_pdf = tmp / "stale.pdf"
        _make_mem_pdf(stale_pdf, ["Beta", "Alpha"])
        orig_stale = stale_pdf.read_bytes()
        if inject_outline(stale_pdf, tex_path=stale_tex) == 0 or stale_pdf.read_bytes() != orig_stale:
            print("自测失败：倒退 .toc 未中止注入或改动了原 PDF。", file=sys.stderr)
            return 1

        # 4. P1-1 & P1-2 LaTeX 解析边界全覆盖（含 \verb|100%|、\verb|\section{Fake} %|、\\%、注释 verbatim、重复 \input、无花括号 \input、\include、\LaTeX、邻接星号节与 \pdfbookmark）
        (tmp / "rep.tex").write_text("\\section{重复节}\n", encoding="utf-8")
        (tmp / "inc.tex").write_text("\\section{包含节}\n", encoding="utf-8")
        complex_tex = tmp / "complex.tex"
        complex_tex.write_text(
            "\\begin{document}\n"
            "\\section{\\textbf{嵌套\\emph{样式}}与\\texorpdfstring{\\textbf{公式}}{纯文本}}\n"
            "\\\\%\\section{真注释假标题}\n"
            "\\verb|100%| \\section{紧跟百分号}\n"
            "\\verb|\\section{Fake} %| \\section{紧跟伪节}\n"
            "% \\begin{verbatim}\n"
            "\\section{\\LaTeX}\n"
            "% \\end{verbatim}\n"
            "\\verb|\\section{行内假标题}|\n"
            "\\section[短标{]}题]{完整长标题}\n"
            "\\begin{verbatim}\n\\section{环境假标题}\n\\end{verbatim}\n"
            "\\section*{Unlisted}\n"
            "\\section*{Listed}\\addcontentsline{toc}{section}{Listed}\n"
            "\\section*{First}\\pdfbookmark[1]{Alternate}{id}\n"
            "\\input rep.tex\n"
            "\\input{rep}\n"
            "\\include{inc}\n"
            "\\end{document}\n",
            encoding="utf-8",
        )
        extracted, diag = extract_tex_headings(complex_tex)
        expected_complex = [
            (1, "嵌套样式与纯文本"),
            (1, "紧跟百分号"),
            (1, "紧跟伪节"),
            (1, "LaTeX"),
            (1, "短标]题"),
            (1, "Listed"),
            (1, "Alternate"),
            (1, "重复节"),
            (1, "重复节"),
            (1, "包含节"),
        ]
        if diag or extracted != expected_complex:
            print(f"自测失败：复杂 LaTeX 提取结果异常：{extracted}（期望 {expected_complex}，诊断 {diag}）。", file=sys.stderr)
            return 1

        # 3e. 顶部 8pt 浮点临界页眉（基线 72pt vs 80pt）"Methods" 不得抢先匹配第 2 页正文真实标题 "Methods"
        hdr_pdf = tmp / "running_hdr.pdf"
        doc_hdr = pymupdf.open()
        doc_hdr.new_page()
        doc_hdr.new_page()
        doc_hdr[0].insert_text((72, 72), "Methods", fontname="helv")
        doc_hdr[0].insert_text((72, 140), "Intro text", fontname="helv")
        doc_hdr[1].insert_text((72, 80), "Methods", fontname="helv")
        doc_hdr[1].insert_text((72, 140), "Methods", fontname="helv")
        doc_hdr.save(hdr_pdf)
        doc_hdr.close()
        hdr_out = tmp / "hdr_out.pdf"
        if inject_outline(hdr_pdf, tex_path=dot_tex, out_path=hdr_out) != 0:
            print("自测失败：running_hdr 注入失败。", file=sys.stderr)
            return 1
        with pymupdf.open(hdr_out) as dhdr:
            if dhdr.get_toc() != [[1, "Methods", 2]]:
                print(f"自测失败：60pt 重复页眉抢先匹配：{dhdr.get_toc()}", file=sys.stderr)
                return 1

        # 5. 双层完整可点击目录正向用例（链接覆盖真实目录项文本）
        full_pdf = tmp / "full.pdf"
        doc2 = pymupdf.open()
        doc2.new_page()
        doc2.new_page()
        doc2.new_page()
        doc2[1].insert_text((72, 72), "1 Introduction", fontname="helv")
        doc2[2].insert_text((72, 72), "2 Conclusion", fontname="helv")
        tp = doc2[0]
        tp.insert_text((72, 72), "Contents", fontname="helv")
        for idx_l, (lbl_txt, target_p) in enumerate((("1 Introduction .... 2", 1), ("2 Conclusion .... 3", 2))):
            rect = pymupdf.Rect(72, 100 + idx_l * 20, 300, 115 + idx_l * 20)
            tp.insert_text((72, 112 + idx_l * 20), lbl_txt, fontname="helv")
            tp.insert_link({"kind": pymupdf.LINK_GOTO, "from": rect, "page": target_p})
        doc2.set_toc([[1, "Abstract", 1], [1, "1 Introduction", 2], [2, "1.1 Motivation", 2], [1, "2 Conclusion", 3]])
        doc2.save(full_pdf)
        doc2.close()
        errs_full, warns_full = check_pdf_toc(full_pdf, md_path=md_file, require_inline_toc=True)
        if errs_full or warns_full:
            print(f"自测失败：双层完整可点击目录 PDF 出现误报：errs={errs_full}, warns={warns_full}", file=sys.stderr)
            return 1

    print("自测通过：Markdown/LaTeX 章节树严格对账、语义保留、安全注入原件保护、零链接拦截与全部边界反例均符合预期。")
    return 0


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = ChineseArgumentParser(
        add_help=False,
        description="校验论文 PDF 是否自带多级侧边栏书签大纲与（可选）内嵌可点击目录，并支持按 Markdown（--md）或 LaTeX（--tex）章节树严格对账与安全补注书签。",
    )
    parser._positionals.title = "位置参数"
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示此帮助信息并退出")
    parser.add_argument("pdf", nargs="?", help="待检查或补注的 PDF 文件路径")
    parser.add_argument("--md", default="", help="对应 Markdown 源稿路径（用于章节树对账或安全书签注入）")
    parser.add_argument("--tex", default="", help="对应 LaTeX 源稿路径（用于 \\section/\\subsection 章节树对账或安全书签注入）")
    parser.add_argument("--no-inline-toc", action="store_true", help="声明双栏投稿模板禁用正文目录页，仅校验侧边栏书签大纲")
    parser.add_argument("--front-pages", type=int, default=4, help="扫描内嵌目录的前部页数范围（默认 4）")
    parser.add_argument("--inject-outline", action="store_true", help="依据 --md 或 --tex 标题层级为 PDF 安全注入侧边栏书签大纲")
    parser.add_argument("--out", default="", help="配合 --inject-outline 使用的输出 PDF 路径（省略则验证通过后原地原子替换）")
    parser.add_argument("--selftest", action="store_true", help="运行内置自测并退出")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.selftest:
        return run_selftest()
    if not args.pdf:
        print("错误：请指定待检查的 PDF 文件路径（或使用 --selftest）。", file=sys.stderr)
        return 2

    pdf_path = Path(args.pdf)
    if not pdf_path.is_file():
        print(f"错误：找不到 PDF 文件：{pdf_path}", file=sys.stderr)
        return 2

    md_path = Path(args.md) if args.md else None
    if md_path is not None and not md_path.is_file():
        print(f"错误：找不到 Markdown 源稿：{md_path}", file=sys.stderr)
        return 2

    tex_path = Path(args.tex) if args.tex else None
    if tex_path is not None and not tex_path.is_file():
        print(f"错误：找不到 LaTeX 源稿：{tex_path}", file=sys.stderr)
        return 2

    if args.inject_outline:
        if md_path is None and tex_path is None:
            print("错误：使用 --inject-outline 时必须通过 --md 或 --tex 指定源稿。", file=sys.stderr)
            return 2
        out_path = Path(args.out) if args.out else None
        rc = inject_outline(
            pdf_path,
            md_path=md_path,
            tex_path=tex_path,
            out_path=out_path,
            require_inline_toc=not args.no_inline_toc,
            front_pages=args.front_pages,
        )
        if rc != 0:
            return rc
        pdf_path = out_path if out_path is not None else pdf_path

    errors, warnings = check_pdf_toc(
        pdf_path,
        md_path=md_path,
        tex_path=tex_path,
        require_inline_toc=not args.no_inline_toc,
        front_pages=args.front_pages,
    )
    for w in warnings:
        print(f"[警告] {w}")
    for e in errors:
        print(f"[严重] {e}")

    if not errors:
        with pymupdf.open(pdf_path) as doc:
            print(
                f"检查通过：{pdf_path.name}（共 {len(doc)} 页，侧边栏书签 {len(doc.get_toc())} 条"
                f"{'，含内嵌可点击目录' if not args.no_inline_toc else '，仅校验侧边栏书签'}）。"
            )
        return 0

    print(f"检查未通过：共 {len(errors)} 项严重问题、{len(warnings)} 项警告。")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
