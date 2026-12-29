#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pymupdf"]
# ///
"""论文 PDF 双层目录（侧边栏书签大纲 + 内嵌可点击目录）校验与书签补注脚本。"""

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
INLINE_TOC_TITLE_RE = re.compile(r"(?:^|\n)\s*(?:目\s*录|文章目录|内容目录|Table\s+of\s+Contents|Contents)\s*(?:\n|$)", re.IGNORECASE)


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


def _clean_md_heading(raw: str) -> str:
    s = raw.strip()
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = re.sub(r"\$([^$]+)\$", r"\1", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def _norm_for_match(text: str) -> str:
    return re.sub(r"[\s`*_~（）()【】《》：:、，,。.;；\-—–]+", "", text).lower()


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


def build_toc_from_md(doc: pymupdf.Document, headings: Sequence[tuple[int, str]]) -> list[list[object]]:
    """按文档阅读顺序为 Markdown 标题匹配 PDF 中的真实 1-indexed 页码，确保单调不减。"""
    page_norms = [_norm_for_match(page.get_text("text")) for page in doc]
    toc: list[list[object]] = []
    cursor = 0
    prev_level = 0
    for raw_level, title in headings:
        # PyMuPDF 要求大纲层级首次为 1 且后续每次最多递增 1
        level = 1 if prev_level == 0 else min(raw_level, prev_level + 1)
        needle = _norm_for_match(title)
        short_needle = needle[:18] if len(needle) > 18 else needle
        found_idx: int | None = None
        for idx in range(cursor, len(page_norms)):
            if needle and needle in page_norms[idx]:
                found_idx = idx
                break
        if found_idx is None and short_needle:
            for idx in range(cursor, len(page_norms)):
                if short_needle in page_norms[idx]:
                    found_idx = idx
                    break
        page_no = (found_idx + 1) if found_idx is not None else (cursor + 1)
        if found_idx is not None:
            cursor = found_idx
        toc.append([level, title, page_no])
        prev_level = level
    return toc


def inject_outline(pdf_path: Path, md_path: Path, out_path: Path | None = None) -> int:
    """从 Markdown 标题构建并原子注入 PDF 侧边栏书签大纲。"""
    headings = extract_md_headings(md_path)
    if not headings:
        print(f"错误：未在 {md_path} 中提取到任何二级及以上标题。", file=sys.stderr)
        return 2
    target = out_path if out_path is not None else pdf_path
    with pymupdf.open(pdf_path) as doc:
        toc = build_toc_from_md(doc, headings)
        doc.set_toc(toc)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".toc_tmp_", suffix=".pdf", dir=str(target.parent))
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            doc.save(tmp_path, deflate=True, garbage=3)
            os.replace(tmp_path, target)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
    print(f"已写入 {len(toc)} 条多级 PDF 书签大纲至：{target}")
    return 0


def check_pdf_toc(
    pdf_path: Path,
    *,
    md_path: Path | None,
    require_inline_toc: bool,
    front_pages: int = 4,
) -> tuple[list[str], list[str]]:
    """校验 PDF 侧边栏书签大纲与（可选）内嵌可点击目录，返回 (errors, warnings)。"""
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
                    warnings.append(f"书签第 {idx} 条「{title}」页码（第 {pno} 页）倒退于前一条（第 {prev_page} 页）。")
                if prev_level == 0 and lvl != 1:
                    errors.append(f"书签首条层级为 {lvl}（应从 1 级开始）。")
                elif prev_level > 0 and lvl > prev_level + 1:
                    errors.append(f"书签第 {idx} 条「{title}」层级跳级（{prev_level} → {lvl}）。")
                prev_page = max(prev_page, pno)
                prev_level = lvl

            if md_path is not None:
                md_headings = extract_md_headings(md_path)
                toc_norms = [_norm_for_match(str(e[1])) for e in toc]
                missing = [
                    title
                    for lvl, title in md_headings
                    if lvl <= 2 and _norm_for_match(title) not in toc_norms
                ]
                if missing:
                    sample = "、".join(missing[:5])
                    suffix = f" 等共 {len(missing)} 项" if len(missing) > 5 else ""
                    errors.append(f"PDF 侧边栏书签缺少文稿一/二级标题：{sample}{suffix}。")

        # 2. 文档内嵌可点击目录校验（前 front_pages 页）
        if require_inline_toc:
            scan_limit = min(page_count, max(1, front_pages))
            found_toc_page: int | None = None
            goto_links_on_toc_pages = 0
            for pidx in range(scan_limit):
                page = doc[pidx]
                txt = page.get_text("text")
                if found_toc_page is None and INLINE_TOC_TITLE_RE.search(txt):
                    found_toc_page = pidx + 1
                if found_toc_page is not None and pidx + 1 <= found_toc_page + 1:
                    links = page.get_links()
                    goto_links_on_toc_pages += sum(
                        1 for lk in links if lk.get("kind") == pymupdf.LINK_GOTO
                    )

            if found_toc_page is None:
                errors.append(
                    f"前 {scan_limit} 页未检测到文档内嵌目录（标题「目录 / Contents」）；"
                    "单栏论文/中文长文 PDF 须在摘要后、正文前提供内嵌可点击目录（双栏投稿模板禁用目录页时请显式传入 --no-inline-toc）。"
                )
            elif goto_links_on_toc_pages < 3:
                warnings.append(
                    f"第 {found_toc_page} 页检测到内嵌目录标题，但内部跳转链接仅 {goto_links_on_toc_pages} 个，建议确保目录项支持点击跳转。"
                )

    return errors, warnings


def run_selftest() -> int:
    """构造临时 PDF 验证：无目录拦阻、书签注入成功、双层完整目录通过。"""
    with tempfile.TemporaryDirectory(prefix="check_pdf_toc_test_") as td:
        tmp = Path(td)
        md_file = tmp / "sample.md"
        md_file.write_text(
            "# 示例论文\n\n## 摘要\n内容。\n\n## 一、引言\n引言内容。\n\n### 1.1 研究动机\n动机。\n\n## 二、结论\n结论内容。\n",
            encoding="utf-8",
        )

        # 1. 构造无大纲、无内嵌目录的裸 PDF -> 必须检出两项错误
        bare_pdf = tmp / "bare.pdf"
        doc = pymupdf.open()
        p1 = doc.new_page()
        p1.insert_text((72, 72), "Abstract / 摘要", fontname="helv")
        p2 = doc.new_page()
        p2.insert_text((72, 72), "1 Introduction", fontname="helv")
        p3 = doc.new_page()
        p3.insert_text((72, 72), "2 Conclusion", fontname="helv")
        doc.save(bare_pdf)
        doc.close()

        errs_bare, _ = check_pdf_toc(bare_pdf, md_path=None, require_inline_toc=True)
        if len(errs_bare) < 2:
            print(f"自测失败：无目录裸 PDF 未同时检出书签缺失与内嵌目录缺失：{errs_bare}", file=sys.stderr)
            return 1

        # 2. 注入书签并验证 --no-inline-toc 通过
        injected_pdf = tmp / "injected.pdf"
        rc = inject_outline(bare_pdf, md_file, injected_pdf)
        if rc != 0:
            print("自测失败：inject_outline 返回非零。", file=sys.stderr)
            return 1
        errs_inj, _ = check_pdf_toc(injected_pdf, md_path=md_file, require_inline_toc=False)
        if errs_inj:
            print(f"自测失败：注入书签后仍报错：{errs_inj}", file=sys.stderr)
            return 1

        # 3. 构造双层目录完整 PDF（含内嵌 Contents + LINK_GOTO + 完整书签）-> 必须 0 错误 0 警告
        full_pdf = tmp / "full.pdf"
        doc2 = pymupdf.open()
        doc2.new_page()
        doc2.new_page().insert_text((72, 72), "Section 1", fontname="helv")
        doc2.new_page().insert_text((72, 72), "Section 2", fontname="helv")
        tp = doc2[0]
        tp.insert_text((72, 72), "Contents", fontname="helv")
        for idx_l, target_p in enumerate((1, 1, 2)):
            rect = pymupdf.Rect(72, 100 + idx_l * 20, 300, 115 + idx_l * 20)
            tp.insert_text((72, 112 + idx_l * 20), f"Section {idx_l + 1}", fontname="helv")
            tp.insert_link({"kind": pymupdf.LINK_GOTO, "from": rect, "page": target_p})
        doc2.set_toc([[1, "摘要", 1], [1, "一、引言", 2], [2, "1.1 研究动机", 2], [1, "二、结论", 3]])
        doc2.save(full_pdf)
        doc2.close()

        errs_full, warns_full = check_pdf_toc(full_pdf, md_path=md_file, require_inline_toc=True)
        if errs_full or warns_full:
            print(f"自测失败：双层完整目录 PDF 出现误报：errs={errs_full}, warns={warns_full}", file=sys.stderr)
            return 1

    print("自测通过：PDF 书签大纲校验、内嵌目录校验与自动补注功能均符合预期。")
    return 0


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = ChineseArgumentParser(
        add_help=False,
        description="校验论文 PDF 是否自带多级侧边栏书签大纲与内嵌可点击目录，并支持按 Markdown 标题自动补注书签。",
    )
    parser._positionals.title = "位置参数"
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示此帮助信息并退出")
    parser.add_argument("pdf", nargs="?", help="待检查或补注的 PDF 文件路径")
    parser.add_argument("--md", default="", help="对应 Markdown 源稿路径（用于标题完整性对账或书签注入）")
    parser.add_argument("--no-inline-toc", action="store_true", help="声明双栏投稿模板禁用正文目录页，仅校验侧边栏书签大纲")
    parser.add_argument("--front-pages", type=int, default=4, help="扫描内嵌目录的前部页数范围（默认 4）")
    parser.add_argument("--inject-outline", action="store_true", help="依据 --md 标题层级为 PDF 原子注入侧边栏书签大纲")
    parser.add_argument("--out", default="", help="配合 --inject-outline 使用的输出 PDF 路径（省略则原地原子替换）")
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

    if args.inject_outline:
        if md_path is None:
            print("错误：使用 --inject-outline 时必须通过 --md 指定 Markdown 源稿。", file=sys.stderr)
            return 2
        out_path = Path(args.out) if args.out else None
        rc = inject_outline(pdf_path, md_path, out_path)
        if rc != 0:
            return rc
        pdf_path = out_path if out_path is not None else pdf_path

    errors, warnings = check_pdf_toc(
        pdf_path,
        md_path=md_path,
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
                f"{'，含内嵌目录' if not args.no_inline_toc else '，仅校验侧边栏书签'}）。"
            )
        return 0

    print(f"检查未通过：共 {len(errors)} 项严重问题、{len(warnings)} 项警告。")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
