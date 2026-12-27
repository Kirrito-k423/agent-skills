#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pymupdf", "fonttools", "pillow"]
# ///
"""将 HTML/SVG 或 Matplotlib Python 脚本渲染为单页矢量 PDF 与高清 PNG。

用法示例：
  uv run --no-project --with pymupdf --with fonttools --with pillow \
    scripts/printpage.py figure.html --out out/figure.pdf --scale 3

  uv run --no-project --with pymupdf --with fonttools --with pillow --with matplotlib --with numpy \
    scripts/printpage.py plot.py --out out/plot.pdf --scale 3

核心保证（修复原版旧产物冒充新结果与多页静默吞错问题）：
1. 始终在全新临时目录构建，向 Python 脚本显式传入 `--out <tmp.pdf>`，绝不复用目标位置已有的旧 PDF。
2. 校验输出 PDF 必须新建、非空、单页（多页直接报错拒绝）且包含可见墨迹。
3. 校验通过后才通过原子替换落盘，并从该 PDF 渲染同源 PNG 与元数据清单。
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

import pymupdf
from fontTools.ttLib import TTFont

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import atomic_replace_bytes, sha256_file, write_json_atomic  # noqa: E402

CHROME_CANDIDATES = [
    os.environ.get("CHROME", ""),
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "chrome",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]


def find_chrome() -> str:
    """查找可用的 Chrome / Chromium 可执行文件。"""
    for item in CHROME_CANDIDATES:
        if not item:
            continue
        p = pathlib.Path(item)
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
        resolved = shutil.which(item)
        if resolved:
            return resolved
    raise SystemExit("错误：未找到 Chrome 或 Chromium，请安装后重试或设置 CHROME 环境变量。")


def build_font_css(font_dirs: list[pathlib.Path]) -> str:
    """扫描目录中的 TTF/OTF 字体并生成 @font-face 规则。"""
    rules: dict[tuple[str, int, str], str] = {}
    for folder in font_dirs:
        if not folder or not folder.is_dir():
            continue
        for f in sorted(folder.rglob("*")):
            if f.suffix.lower() not in (".ttf", ".otf"):
                continue
            try:
                with TTFont(f, lazy=True) as t:
                    family = t["name"].getDebugName(16) or t["name"].getDebugName(1)
                    weight = int(t["OS/2"].usWeightClass)
                    style = "italic" if (t["OS/2"].fsSelection & 1) or t["post"].italicAngle else "normal"
            except Exception:
                continue
            if family:
                rules[(family, weight, style)] = (
                    f'@font-face{{font-family:"{family}";font-weight:{weight};'
                    f'font-style:{style};src:url("{f.resolve().as_uri()}")}}'
                )
    return f"<style>{''.join(rules.values())}</style>" if rules else ""


def render_html_to_pdf(html_path: pathlib.Path, out_pdf: pathlib.Path, font_dirs: list[pathlib.Path]) -> None:
    """通过 Chrome Headless 在隔离配置目录中将 HTML/SVG 打印为矢量 PDF。"""
    chrome_bin = find_chrome()
    raw_html = html_path.read_text(encoding="utf-8")
    css = build_font_css(font_dirs)
    # 注入打印防偏移基线样式，但不强行加 overflow:hidden 以免掩盖裁边错误
    base_css = "<style>@media print{-webkit-print-color-adjust:exact;print-color-adjust:exact;}</style>"
    injected = base_css + css
    if re.search(r"<head[^>]*>", raw_html, flags=re.IGNORECASE):
        html_text = re.sub(r"(<head[^>]*>)", lambda m: m.group(1) + injected, raw_html, count=1, flags=re.IGNORECASE)
    else:
        html_text = injected + raw_html

    root_flags = ["--no-sandbox"] if hasattr(os, "geteuid") and os.geteuid() == 0 else []

    with tempfile.TemporaryDirectory(prefix="paperfig-chrome-") as workdir:
        work = pathlib.Path(workdir)
        # 复制源 HTML 同目录下的本地静态资源引用（如需要），并在同目录建临时文件确保相对路径有效
        tmp_html = html_path.with_name(f".{html_path.stem}.{os.getpid()}.print.html")
        tmp_html.write_text(html_text, encoding="utf-8")
        try:
            last_err = ""
            for attempt in range(3):
                profile = work / f"profile_{attempt}"
                profile.mkdir(parents=True, exist_ok=True)
                if out_pdf.exists():
                    out_pdf.unlink()
                cmd = [
                    chrome_bin,
                    *root_flags,
                    "--headless",
                    "--disable-gpu",
                    "--allow-file-access-from-files",
                    "--hide-scrollbars",
                    f"--user-data-dir={profile}",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--no-pdf-header-footer",
                    "--virtual-time-budget=8000",
                    "--run-all-compositor-stages-before-draw",
                    f"--print-to-pdf={out_pdf}",
                    tmp_html.resolve().as_uri(),
                ]
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
                if out_pdf.is_file() and out_pdf.stat().st_size > 0:
                    return
                last_err = (proc.stderr or proc.stdout or f"退出码 {proc.returncode}")[-800:]
                time.sleep(1.0)
            raise SystemExit(f"错误：Chrome 打印 PDF 失败：{last_err}")
        finally:
            tmp_html.unlink(missing_ok=True)


def render_py_to_pdf(py_path: pathlib.Path, out_pdf: pathlib.Path, extra_args: list[str]) -> None:
    """执行 Matplotlib Python 绘图脚本，显式要求产出至隔离临时路径 out_pdf。"""
    if out_pdf.exists():
        out_pdf.unlink()
    cmd = [sys.executable, str(py_path), "--out", str(out_pdf), *extra_args]
    env = os.environ.copy()
    env["PAPERFIG_OUT_PDF"] = str(out_pdf)
    proc = subprocess.run(cmd, cwd=py_path.parent, capture_output=True, text=True, env=env, timeout=180)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout)[-1500:]
        raise SystemExit(f"错误：绘图脚本执行失败（退出码 {proc.returncode}）：\n{detail}")
    if not out_pdf.is_file() or out_pdf.stat().st_size == 0:
        raise SystemExit(
            f"错误：绘图脚本已退出，但未生成目标 PDF：{out_pdf}\n"
            "请确保脚本接受 --out <pdf_path> 参数（或读取环境变量 PAPERFIG_OUT_PDF）并将新文件写入该路径。"
        )


def page_has_visible_ink(page: pymupdf.Page) -> bool:
    """检查 PDF 页面是否含非纯白可见像素，防止空白页通过构建。"""
    pix = page.get_pixmap(matrix=pymupdf.Matrix(1.0, 1.0), alpha=False)
    samples = pix.samples
    # 只要存在任何非 255 字节即认为存在可见墨迹
    return any(b < 250 for b in samples)


def render_source(
    source: pathlib.Path,
    out_pdf: pathlib.Path,
    out_png: pathlib.Path | None = None,
    font_dirs: list[pathlib.Path] | None = None,
    scale: float = 3.0,
    allow_multipage: bool = False,
    meta_path: pathlib.Path | None = None,
    script_args: list[str] | None = None,
) -> dict:
    """完整渲染管线：隔离构建 → 完整性验证 → 原子替换 → 3× PNG 导出。"""
    src = source.resolve()
    if not src.is_file():
        raise SystemExit(f"错误：找不到输入源文件：{src}")
    dst_pdf = out_pdf.resolve()
    dst_png = out_png.resolve() if out_png else dst_pdf.with_suffix(".png")

    with tempfile.TemporaryDirectory(prefix="paperfig-build-") as build_dir:
        tmp_pdf = pathlib.Path(build_dir) / "output.pdf"
        suffix = src.suffix.lower()
        if suffix in (".html", ".htm", ".svg"):
            if suffix == ".svg":
                raise SystemExit("错误：请将 SVG 包装在声明了 @page { size: Wpt Hpt; margin: 0 } 的 HTML 中再打印。")
            render_html_to_pdf(src, tmp_pdf, font_dirs or [])
        elif suffix == ".py":
            render_py_to_pdf(src, tmp_pdf, script_args or [])
        else:
            raise SystemExit(f"错误：不支持的输入类型 {suffix}，仅支持 .html/.htm 与 .py。")

        # 打开并校验 PDF 完整性
        try:
            doc = pymupdf.open(tmp_pdf)
        except Exception as exc:
            raise SystemExit(f"错误：生成的 PDF 无法打开：{exc}") from exc

        with doc:
            pages = len(doc)
            if pages == 0:
                raise SystemExit("错误：生成的 PDF 为空（0 页）。")
            if pages > 1 and not allow_multipage:
                raise SystemExit(
                    f"错误：生成的 PDF 溢出为 {pages} 页，已拒绝覆盖目标产物。请检查 @page 尺寸、边距或元素溢出。"
                )
            page = doc[0]
            rect = page.rect
            if not page_has_visible_ink(page):
                raise SystemExit("错误：生成的 PDF 首页为纯白空白页，已拒绝覆盖目标产物。")
            pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
            png_bytes = pix.tobytes("png")

        pdf_bytes = tmp_pdf.read_bytes()
        tmp_manifest = tmp_pdf.with_suffix(".manifest.json")
        manifest_bytes = tmp_manifest.read_bytes() if tmp_manifest.is_file() else None

    # 校验全部通过后原子替换目标 PDF、PNG 及可选 manifest
    atomic_replace_bytes(dst_pdf, pdf_bytes)
    atomic_replace_bytes(dst_png, png_bytes)
    if manifest_bytes is not None:
        atomic_replace_bytes(dst_pdf.with_suffix(".manifest.json"), manifest_bytes)

    result = {
        "source": str(src),
        "source_sha256": sha256_file(src),
        "pdf": str(dst_pdf),
        "pdf_sha256": sha256_file(dst_pdf),
        "png": str(dst_png),
        "png_sha256": sha256_file(dst_png),
        "width_bp": round(float(rect.width), 3),
        "height_bp": round(float(rect.height), 3),
        "pages": pages,
        "png_scale": scale,
    }
    if meta_path:
        write_json_atomic(meta_path, result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="将论文图源码渲染为单页矢量 PDF 与同源 PNG。")
    parser.add_argument("source", type=pathlib.Path, help="输入源文件（.html 或 .py）")
    parser.add_argument("--out", type=pathlib.Path, default=None, help="目标 PDF 路径（默认与源文件同目录同名 .pdf）")
    parser.add_argument("--png", type=pathlib.Path, default=None, help="目标 PNG 路径（默认与 PDF 同名 .png）")
    parser.add_argument("--fonts", type=pathlib.Path, action="append", default=[], help="额外本地字体目录，可多次指定")
    parser.add_argument("--scale", type=float, default=3.0, help="PNG 渲染倍率（每 bp 对应像素数，默认 3.0）")
    parser.add_argument("--allow-multipage", action="store_true", help="允许输出多页 PDF（仅限调试）")
    parser.add_argument("--meta", type=pathlib.Path, default=None, help="可选：输出构建元数据与哈希 JSON 路径")
    parser.add_argument("--script-arg", action="append", default=[], help="透传给 .py 绘图脚本的额外参数")
    args = parser.parse_args(argv)

    out_pdf = args.out if args.out else args.source.with_suffix(".pdf")
    info = render_source(
        source=args.source,
        out_pdf=out_pdf,
        out_png=args.png,
        font_dirs=args.fonts,
        scale=args.scale,
        allow_multipage=args.allow_multipage,
        meta_path=args.meta,
        script_args=args.script_arg,
    )
    print(
        f"[OK] {info['pdf']} ({info['width_bp']:.1f} x {info['height_bp']:.1f} bp, {info['pages']} 页, "
        f"sha256={info['pdf_sha256'][:12]}) -> {info['png']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
