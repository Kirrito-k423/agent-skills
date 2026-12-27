#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pymupdf", "pillow"]
# ///
"""候选论文图双模式拼版与局部放大对照工具。

支持三种模式：
1. grid       外观初选等宽拼版（将候选 PNG/PDF 缩放到统一显示宽度并排对比构图）
2. truescale  同 DPI 原物理尺寸拼版（严格保留 PDF 真实 bp 尺寸比例，不掩盖小字或过密问题）
3. crop       同 DPI 局部放大对比（指定归一化窗口 x0,y0,x1,y1，检视黑圈编号、细线与文字锐度）

用法示例：
  scripts/sheet.py grid compare_fit.png A=a.png B=b.png --per-row 2 --width 1400
  scripts/sheet.py truescale compare_true.png A=a.pdf B=b.pdf --dpi 220 --per-row 2
  scripts/sheet.py crop compare_crop.png A=a.pdf B=b.pdf --box 0.0,0.0,0.5,0.5 --dpi 360
"""

from __future__ import annotations

import argparse
import io
import pathlib
import sys

import pymupdf
from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/Helvetica.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def load_label_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """自动选择支持中文与拉丁字符的本地清晰字体，缺省时回退默认字体。"""
    for fp in FONT_CANDIDATES:
        p = pathlib.Path(fp)
        if p.is_file():
            try:
                return ImageFont.truetype(str(p), size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def open_visual(path: pathlib.Path, dpi: int = 216) -> Image.Image:
    """读取 PNG/JPG 或将 PDF 首页按指定 DPI 渲染为 RGB Image。"""
    p = pathlib.Path(path)
    if not p.is_file():
        raise SystemExit(f"错误：找不到输入图像或 PDF：{p}")
    if p.suffix.lower() == ".pdf":
        with pymupdf.open(p) as doc:
            if len(doc) == 0:
                raise SystemExit(f"错误：PDF 为空：{p}")
            pix = doc[0].get_pixmap(dpi=dpi, alpha=False)
            return Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
    return Image.open(p).convert("RGB")


def compose_cards(
    items: list[tuple[str, Image.Image]],
    out_path: pathlib.Path,
    per_row: int = 2,
    gap: int = 36,
    head: int = 52,
    font_size: int = 28,
    border: bool = True,
) -> tuple[int, int]:
    """按行列排版标签与图像卡片并保存到 out_path。"""
    if not items:
        raise SystemExit("错误：至少需要提供一个拼版项。")
    font = load_label_font(font_size)
    rows = [items[i : i + per_row] for i in range(0, len(items), per_row)]

    col_widths = [0] * min(per_row, len(items))
    row_heights = []
    for row in rows:
        rh = 0
        for idx, (_, im) in enumerate(row):
            col_widths[idx] = max(col_widths[idx], im.width)
            rh = max(rh, im.height + head)
        row_heights.append(rh)

    total_w = sum(col_widths) + gap * (len(col_widths) + 1)
    total_h = sum(row_heights) + gap * (len(row_heights) + 1)

    canvas = Image.new("RGB", (total_w, total_h), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)

    y = gap
    for row, rh in zip(rows, row_heights):
        x = gap
        for idx, (label, im) in enumerate(row):
            draw.text((x, y + 6), label, fill=(20, 24, 30), font=font)
            canvas.paste(im, (x, y + head))
            if border:
                draw.rectangle(
                    [x - 1, y + head - 1, x + im.width, y + head + im.height],
                    outline=(200, 200, 200),
                    width=1,
                )
            x += col_widths[idx] + gap
        y += rh + gap

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)
    return canvas.size


def parse_items(raw_items: list[str]) -> list[tuple[str, pathlib.Path]]:
    parsed = []
    for item in raw_items:
        if "=" not in item:
            raise SystemExit(f"错误：拼版参数格式必须为 标签=文件路径，收到：{item}")
        label, fp = item.split("=", 1)
        parsed.append((label.strip(), pathlib.Path(fp.strip())))
    return parsed


def cmd_grid(args: argparse.Namespace) -> int:
    cards = []
    for label, fp in parse_items(args.items):
        im = open_visual(fp, dpi=args.dpi)
        new_h = max(1, round(im.height * args.width / im.width))
        resized = im.resize((args.width, new_h), Image.Resampling.LANCZOS)
        cards.append((label, resized))
    size = compose_cards(cards, args.out, per_row=args.per_row, gap=args.gap)
    print(f"[OK] 等宽拼版已生成：{args.out} ({size[0]}x{size[1]} px，共 {len(cards)} 图)")
    return 0


def cmd_truescale(args: argparse.Namespace) -> int:
    cards = []
    for label, fp in parse_items(args.items):
        if fp.suffix.lower() != ".pdf":
            raise SystemExit(f"错误：truescale 模式要求输入为矢量 PDF 以保真实物理比例：{fp}")
        with pymupdf.open(fp) as doc:
            r = doc[0].rect
            dim_note = f"{label} ({r.width:.1f}×{r.height:.1f} bp @ {args.dpi} DPI)"
            pix = doc[0].get_pixmap(dpi=args.dpi, alpha=False)
            im = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
        cards.append((dim_note, im))
    size = compose_cards(cards, args.out, per_row=args.per_row, gap=args.gap)
    print(f"[OK] 同物理尺寸拼版已生成：{args.out} ({size[0]}x{size[1]} px，共 {len(cards)} 图)")
    return 0


def cmd_crop(args: argparse.Namespace) -> int:
    parts = [float(v.strip()) for v in args.box.split(",")]
    if len(parts) != 4 or not (0.0 <= parts[0] < parts[2] <= 1.0 and 0.0 <= parts[1] < parts[3] <= 1.0):
        raise SystemExit("错误：--box 必须为 4 个归一化坐标 x0,y0,x1,y1，且满足 0<=x0<x1<=1、0<=y0<y1<=1。")
    x0, y0, x1, y1 = parts
    cards = []
    for label, fp in parse_items(args.items):
        im = open_visual(fp, dpi=args.dpi)
        box_px = (
            round(im.width * x0),
            round(im.height * y0),
            round(im.width * x1),
            round(im.height * y1),
        )
        cards.append((f"{label} [局部放大]", im.crop(box_px)))
    size = compose_cards(cards, args.out, per_row=args.per_row, gap=args.gap)
    print(f"[OK] 局部放大拼版已生成：{args.out} ({size[0]}x{size[1]} px，共 {len(cards)} 图)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="论文图候选拼版与局部对照工具。")
    sub = parser.add_subparsers(dest="mode", required=True)

    p_grid = sub.add_parser("grid", help="等宽外观初选拼版")
    p_grid.add_argument("out", type=pathlib.Path, help="输出拼版 PNG 路径")
    p_grid.add_argument("items", nargs="+", help="形如 标签=路径 的输入项")
    p_grid.add_argument("--width", type=int, default=1400, help="每张图的统一显示宽度（px，默认 1400）")
    p_grid.add_argument("--per-row", type=int, default=2, help="每行图数（默认 2）")
    p_grid.add_argument("--dpi", type=int, default=216, help="若输入为 PDF 时的光栅化 DPI")
    p_grid.add_argument("--gap", type=int, default=36, help="卡片间距（px）")
    p_grid.set_defaults(func=cmd_grid)

    p_true = sub.add_parser("truescale", help="同 DPI 原物理尺寸 PDF 拼版")
    p_true.add_argument("out", type=pathlib.Path, help="输出拼版 PNG 路径")
    p_true.add_argument("items", nargs="+", help="形如 标签=pdf路径 的输入项")
    p_true.add_argument("--dpi", type=int, default=220, help="统一渲染 DPI（默认 220）")
    p_true.add_argument("--per-row", type=int, default=2, help="每行图数（默认 2）")
    p_true.add_argument("--gap", type=int, default=36, help="卡片间距（px）")
    p_true.set_defaults(func=cmd_truescale)

    p_crop = sub.add_parser("crop", help="局部放大对比拼版")
    p_crop.add_argument("out", type=pathlib.Path, help="输出拼版 PNG 路径")
    p_crop.add_argument("items", nargs="+", help="形如 标签=路径 的输入项")
    p_crop.add_argument("--box", required=True, help="归一化裁剪框 x0,y0,x1,y1，如 0.0,0.0,0.5,0.5")
    p_crop.add_argument("--dpi", type=int, default=360, help="渲染 DPI（默认 360）")
    p_crop.add_argument("--per-row", type=int, default=2, help="每行图数（默认 2）")
    p_crop.add_argument("--gap", type=int, default=36, help="卡片间距（px）")
    p_crop.set_defaults(func=cmd_crop)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
