#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pymupdf", "pillow"]
# ///
"""顶会论文图矢量 PDF 印刷级硬门禁检查脚本。

用法示例：
  uv run --no-project --with pymupdf --with pillow \
    scripts/figcheck.py out/figure.pdf --width 504 --manifest out/figure.manifest.json

  uv run --no-project --with pymupdf --with pillow \
    scripts/figcheck.py out/figure.pdf --tex-pt 240.0 --floor 6.5

相比原版 PaperDraw figcheck 修复的核心问题：
1. 拦截空白页与整页光栅位图冒充矢量图。
2. 统一 TeX pt → PDF bp 换算（72/72.27），支持按最终插入槽宽折算印刷字号与线宽。
3. 修复子串漏检（LOAD vs RELOAD 真实重叠必报），仅豁免同文案同位置光晕描边。
4. 对 45°/90° 等旋转标签使用定向包围四边形 + SAT 多边形求交，消除 45° 正常标签误报。
5. 支持 --manifest 核对预期文字完整出现（抓出截字与 SVG 超视口），并精确白名单化黑圈编号与裁剪斜纹。
6. 线段与文字求交前先按绘图 clip 裁剪，减少斜纹误报；Type 3 字体默认列为 ERROR。
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import pathlib
import re
import sys
from typing import Any

import pymupdf

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import load_tokens, sha256_file, tex_pt_to_bp  # noqa: E402


def _rect_iou(a: pymupdf.Rect, b: pymupdf.Rect) -> float:
    inter = a & b
    if inter.is_empty:
        return 0.0
    ia = inter.get_area()
    ua = a.get_area() + b.get_area() - ia
    return ia / ua if ua > 1e-9 else 0.0


def _span_obb(span: dict[str, Any]) -> list[tuple[float, float]]:
    """基于 span 的方向向量与 bbox 构造收紧的定向包围四边形（OBB），支持任意旋转角度。"""
    x0, y0, x1, y1 = span["bbox"]
    dx, dy = span.get("dir", (1.0, 0.0))
    norm = math.hypot(dx, dy)
    if norm < 1e-9:
        ux, uy = 1.0, 0.0
    else:
        ux, uy = dx / norm, dy / norm
    # 垂直于阅读方向的法向量
    vx, vy = -uy, ux

    # 水平或垂直文字直接沿坐标轴收紧，最稳定
    if abs(ux) >= 0.995:
        h = y1 - y0
        r = pymupdf.Rect(x0 + 0.25, y0 + 0.20 * h, x1 - 0.25, y1 - 0.18 * h)
        if r.is_empty:
            r = pymupdf.Rect(x0, y0, x1, y1)
        return [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)]
    if abs(uy) >= 0.995:
        w = x1 - x0
        r = pymupdf.Rect(x0 + 0.20 * w, y0 + 0.25, x1 - 0.20 * w, y1 - 0.25)
        if r.is_empty:
            r = pymupdf.Rect(x0, y0, x1, y1)
        return [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)]

    # 倾斜旋转文字（如 45°）：根据字号与 bbox 中心反推沿阅读方向长度与紧凑行高
    size = float(span.get("size", 7.0))
    cx = (x0 + x1) * 0.5
    cy = (y0 + y1) * 0.5
    bw = x1 - x0
    bh = y1 - y0
    # 已知旋转矩形外接轴对齐框满足:
    # bw = L*|ux| + H*|uy|, bh = L*|uy| + H*|ux|
    h_est = max(size * 0.72, 1.5)
    c_abs, s_abs = abs(ux), abs(uy)
    cand_l = []
    if c_abs > 0.1:
        cand_l.append((bw - h_est * s_abs) / c_abs)
    if s_abs > 0.1:
        cand_l.append((bh - h_est * c_abs) / s_abs)
    l_est = max(size * 0.5, sum(cand_l) / len(cand_l) if cand_l else math.hypot(bw, bh))
    hl = max(l_est * 0.5 - 0.3, 0.5)
    hh = max(h_est * 0.5 * 0.82, 0.5)

    return [
        (cx - ux * hl - vx * hh, cy - uy * hl - vy * hh),
        (cx + ux * hl - vx * hh, cy + uy * hl - vy * hh),
        (cx + ux * hl + vx * hh, cy + uy * hl + vy * hh),
        (cx - ux * hl + vx * hh, cy - uy * hl + vy * hh),
    ]


def _poly_axes(poly: list[tuple[float, float]]) -> list[tuple[float, float]]:
    axes = []
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        ex, ey = x2 - x1, y2 - y1
        ln = math.hypot(ex, ey)
        if ln > 1e-9:
            axes.append((-ey / ln, ex / ln))
    return axes


def _sat_overlap_depth(p1: list[tuple[float, float]], p2: list[tuple[float, float]]) -> float:
    """SAT 凸多边形求交，返回最小穿透深度（<=0 表示分离）。"""
    min_overlap = float("inf")
    for ax, ay in _poly_axes(p1) + _poly_axes(p2):
        proj1 = [x * ax + y * ay for x, y in p1]
        proj2 = [x * ax + y * ay for x, y in p2]
        ov = min(max(proj1), max(proj2)) - max(min(proj1), min(proj2))
        if ov <= 0.0:
            return 0.0
        if ov < min_overlap:
            min_overlap = ov
    return min_overlap


def _clip_segment_to_rect(
    p: tuple[float, float], q: tuple[float, float], r: pymupdf.Rect
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """Liang-Barsky 裁剪线段 p-q 到矩形 r，返回裁剪后的可见线段。"""
    x0, y0 = p
    x1, y1 = q
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for delta, edge_lo, edge_hi, start in ((dx, r.x0, r.x1, x0), (dy, r.y0, r.y1, y0)):
        if abs(delta) < 1e-9:
            if start < edge_lo or start > edge_hi:
                return None
            continue
        a, b = sorted(((edge_lo - start) / delta, (edge_hi - start) / delta))
        t0 = max(t0, a)
        t1 = min(t1, b)
        if t0 > t1:
            return None
    return ((x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy))


def _seg_hits_rect(p: tuple[float, float], q: tuple[float, float], r: pymupdf.Rect) -> bool:
    return _clip_segment_to_rect(p, q, r) is not None


def _is_dark_color(color: Any) -> bool:
    if not color:
        return False
    if isinstance(color, (int, float)):
        return float(color) < 0.25
    if isinstance(color, (tuple, list)) and len(color) >= 3:
        lum = 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]
        return lum < 0.25
    return False


def _is_light_text_color(color_int: int) -> bool:
    r = ((color_int >> 16) & 255) / 255.0
    g = ((color_int >> 8) & 255) / 255.0
    b = (color_int & 255) / 255.0
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    return lum > 0.72


def _normalize_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _in_any_rect(pt: tuple[float, float], rects: list[pymupdf.Rect], pad: float = 0.8) -> bool:
    x, y = pt
    for r in rects:
        if r.x0 - pad <= x <= r.x1 + pad and r.y0 - pad <= y <= r.y1 + pad:
            return True
    return False


def _page_has_ink(page: pymupdf.Page) -> bool:
    pix = page.get_pixmap(matrix=pymupdf.Matrix(1.0, 1.0), alpha=False)
    return any(b < 250 for b in pix.samples)


def check_pdf(
    pdf_path: pathlib.Path,
    expected_width_bp: float | None = None,
    target_insert_width_bp: float | None = None,
    font_floor_bp: float = 6.5,
    stroke_floor_bp: float = 0.4,
    width_tol_bp: float = 0.75,
    allow_type3: bool = False,
    allow_raster: bool = False,
    manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """执行完整印刷级 PDF 检查，返回结构化事实与问题列表。"""
    doc = pymupdf.open(pdf_path)
    facts: list[str] = []
    findings: list[tuple[str, str, str]] = []
    seen: set[tuple[str, str, str]] = set()

    def add(level: str, group: str, msg: str) -> None:
        item = (level, group, msg)
        if item not in seen:
            seen.add(item)
            findings.append(item)

    with doc:
        n_pages = len(doc)
        if n_pages == 0:
            add("ERROR", "page", "PDF 没有任何页面（0 页）")
            return {"pdf": str(pdf_path), "facts": facts, "findings": findings, "errors": 1, "warnings": 0}

        page = doc[0]
        W, H = float(page.rect.width), float(page.rect.height)
        facts.append(f"页面尺寸    {W:.2f} x {H:.2f} bp，共 {n_pages} 页")

        if n_pages > 1:
            add("ERROR", "page", f"内容溢出为 {n_pages} 页，必须控制在单页")

        if expected_width_bp is not None and abs(W - expected_width_bp) > width_tol_bp:
            add(
                "ERROR",
                "page",
                f"PDF 宽度为 {W:.2f} bp，与目标槽宽 {expected_width_bp:.2f} bp 偏差超过 {width_tol_bp:g} bp",
            )

        scale_factor = (target_insert_width_bp / W) if (target_insert_width_bp and W > 1e-6) else 1.0
        if abs(scale_factor - 1.0) > 0.01:
            facts.append(f"插入缩放    按目标槽宽 {target_insert_width_bp:.2f} bp 折算，比例 {scale_factor:.3f}x")

        # 1. 字体检查
        type3_count = 0
        for _, ext, kind, base, *_ in page.get_fonts(full=True):
            if kind == "Type3":
                type3_count += 1
                continue
            embedded = ext != "n/a"
            facts.append(f"嵌入字体    {base} ({kind}, {'已嵌入 ' + ext if embedded else '未嵌入'})")
            if not embedded:
                add("ERROR", "fonts", f"字体 {base} 未嵌入 PDF")
        if type3_count:
            lvl = "WARN" if allow_type3 else "ERROR"
            add(lvl, "fonts", f"检测到 {type3_count} 个 Type 3 位图字形程序（缺失字体回退或期刊拒收风险）")

        # 2. 提取文字、矢量绘制与光栅图像
        spans: list[dict[str, Any]] = []
        for block in page.get_text("dict").get("blocks", []):
            for line_idx, line in enumerate(block.get("lines", [])):
                for sp in line.get("spans", []):
                    if sp.get("text", "").strip():
                        item = dict(sp)
                        item["dir"] = line.get("dir", (1.0, 0.0))
                        item["line_id"] = (block.get("number", -1), line_idx)
                        spans.append(item)

        drawings_ext = page.get_drawings(extended=True)
        drawings = [d for d in drawings_ext if d.get("type") != "clip"]
        images = page.get_image_info(xrefs=True)
        has_ink = _page_has_ink(page)

        # 2a. 空白页 / 整页位图防伪造检查
        if not has_ink or (len(spans) == 0 and len(drawings) == 0 and len(images) == 0):
            add("ERROR", "content", "页面为空白页或不包含任何可见内容")

        page_area = max(W * H, 1.0)
        img_area_sum = 0.0
        for img in images:
            r = pymupdf.Rect(img["bbox"]) & page.rect
            if not r.is_empty:
                img_area_sum += r.get_area()
        img_coverage = min(img_area_sum / page_area, 1.0)
        facts.append(f"图元构成    文字段 {len(spans)} 个，矢量绘制 {len(drawings)} 个，光栅图 {len(images)} 个（覆盖率 {img_coverage*100:.1f}%）")
        if not allow_raster and img_coverage >= 0.65 and (len(spans) == 0 or len(drawings) <= 2):
            add(
                "ERROR",
                "content",
                f"检测到光栅图像覆盖 {img_coverage*100:.1f}% 页面且缺乏真实矢量文字/路径，疑似整页位图冒充矢量 PDF",
            )

        # 3. 加载可选 manifest 白名单与预期文本
        badge_rects_manifest: list[pymupdf.Rect] = []
        hatch_rects_manifest: list[pymupdf.Rect] = []
        expected_texts: list[str] = []
        if manifest:
            for b in manifest.get("badges", []):
                bb = b.get("bbox")
                if bb and len(bb) == 4:
                    badge_rects_manifest.append(pymupdf.Rect(*bb))
            for h in manifest.get("hatches", []):
                hb = h.get("bbox")
                if hb and len(hb) == 4:
                    hatch_rects_manifest.append(pymupdf.Rect(*hb))
            for t in manifest.get("expected_texts", []):
                if isinstance(t, str) and t.strip():
                    expected_texts.append(t.strip())
                elif isinstance(t, dict) and str(t.get("text", "")).strip():
                    expected_texts.append(str(t["text"]).strip())

        # 4. 预期文本完整性检查（抓出被裁成 REST 的 RESTORE 或 SVG 视口外消失文字）
        if expected_texts:
            full_text = _normalize_ws(" ".join(sp["text"] for sp in spans))
            full_compact = re.sub(r"\s+", "", full_text)
            for exp in expected_texts:
                exp_norm = _normalize_ws(exp)
                exp_compact = re.sub(r"\s+", "", exp_norm)
                if exp_norm not in full_text and exp_compact not in full_compact:
                    add("ERROR", "text_integrity", f"预期标签缺失或被截断：'{exp_norm[:48]}'")

        # 5. 字号分布与印刷最小字号检查
        if spans:
            sizes = collections.Counter(round(sp["size"] * scale_factor * 2) / 2 for sp in spans)
            word_count = sum(len(sp["text"].split()) for sp in spans)
            facts.append(
                "字号统计    "
                + ", ".join(f"{s:g} bp×{n}" for s, n in sorted(sizes.items()))
                + f"（共 {word_count} 词）"
            )
            for sp in spans:
                eff_size = float(sp["size"]) * scale_factor
                if eff_size < font_floor_bp - 0.05:
                    add(
                        "ERROR",
                        "type",
                        f"实际印刷字号 {eff_size:.2f} bp 低于下限 {font_floor_bp:g} bp：'{sp['text'].strip()[:36]}'",
                    )

        # 6. 解析矢量路径（含 extended clip 栈）：区分黑圈编号容器、普通标记、精确裁剪后线段与线宽
        stroke_widths: collections.Counter[float] = collections.Counter()
        badge_marks: list[pymupdf.Rect] = list(badge_rects_manifest)
        ordinary_marks: list[pymupdf.Rect] = []
        clipped_segs: list[tuple[tuple[float, float], tuple[float, float], bool]] = []
        clip_stack: list[tuple[int, pymupdf.Rect]] = []

        for d in drawings_ext:
            lvl = int(d.get("level", 0))
            while clip_stack and clip_stack[-1][0] >= lvl:
                clip_stack.pop()
            if d.get("type") == "clip":
                sc = d.get("scissor")
                if sc is not None:
                    cur = pymupdf.Rect(sc)
                    eff = (clip_stack[-1][1] & cur) if clip_stack else (page.rect & cur)
                    clip_stack.append((lvl, eff))
                continue

            clip = clip_stack[-1][1] if clip_stack else page.rect
            if clip.is_empty:
                continue
            r = pymupdf.Rect(d["rect"]) & clip
            if r.is_empty:
                continue
            fill = d.get("fill")
            color = d.get("color")
            w = d.get("width")

            # 自动识别实心黑圈编号（直径 7–18 bp，高宽比接近圆或胶囊）
            if fill is not None and 6.5 <= r.height <= 18.0 and 6.5 <= r.width <= 24.0:
                if _is_dark_color(fill) and (0.75 <= r.width / max(r.height, 1e-6) <= 1.85):
                    badge_marks.append(r)
                elif 1.5 <= r.width <= 12.0 and 1.5 <= r.height <= 12.0:
                    ordinary_marks.append(r)
            elif fill is not None and 1.5 <= r.width <= 12.0 and 1.5 <= r.height <= 12.0:
                ordinary_marks.append(r)

            if color is not None and w is not None and float(w) > 0:
                eff_w = round(float(w) * scale_factor, 2)
                stroke_widths[eff_w] += 1
                # 检查是否处于 manifest 标注的斜纹框内
                is_hatch_draw = any(
                    not (r & hr).is_empty and (r & hr).get_area() >= 0.7 * max(r.get_area(), 1e-6)
                    for hr in hatch_rects_manifest
                )
                for it in d.get("items", []):
                    if it[0] == "l":
                        p_pt = (float(it[1].x), float(it[1].y))
                        q_pt = (float(it[2].x), float(it[2].y))
                        clipped = _clip_segment_to_rect(p_pt, q_pt, clip)
                        if clipped is not None:
                            clipped_segs.append((clipped[0], clipped[1], is_hatch_draw))

        if stroke_widths:
            facts.append(
                "线宽统计    " + ", ".join(f"{sw:g} bp×{n}" for sw, n in sorted(stroke_widths.items()))
            )
            min_w = min(stroke_widths)
            if min_w < stroke_floor_bp - 1e-3:
                add("WARN", "strokes", f"最细线宽 {min_w:g} bp，低于印刷安全下限 {stroke_floor_bp:g} bp")

        # 7. 页边截字检查 + 文本两两定向多边形碰撞检查（修复子串漏检与 45° 误报）
        span_records = []
        for sp in spans:
            raw_rect = pymupdf.Rect(sp["bbox"])
            obb = _span_obb(sp)
            # 计算收紧后的轴对齐外包框供快速过滤
            xs = [pt[0] for pt in obb]
            ys = [pt[1] for pt in obb]
            tight_aabb = pymupdf.Rect(min(xs), min(ys), max(xs), max(ys))
            span_records.append((sp, raw_rect, tight_aabb, obb))

        for i, (sa, ra, aa, obb_a) in enumerate(span_records):
            ta = sa["text"].strip()
            # 页边裁切检查
            if aa.x0 < -0.25 or aa.y0 < -0.25 or aa.x1 > W + 0.25 or aa.y1 > H + 0.25:
                add("ERROR", "collisions", f"文字触及或超出画布边界：'{ta[:36]}'")

            for sb, rb, ab, obb_b in span_records[i + 1 :]:
                if (aa & ab).is_empty:
                    continue
                tb = sb["text"].strip()
                # 仅在确认为同位置描边/光晕重绘时豁免（同文本 + 高 IoU + 同字号）
                if ta == tb and abs(sa["size"] - sb["size"]) < 0.2 and _rect_iou(ra, rb) >= 0.75:
                    continue
                # 同行紧邻片段（如富文本中粗体与斜体拼接）允许轻微字偶距接触
                if sa["line_id"] == sb["line_id"]:
                    depth = _sat_overlap_depth(obb_a, obb_b)
                    if depth < 2.2:
                        continue
                else:
                    depth = _sat_overlap_depth(obb_a, obb_b)
                    if depth < 0.85:
                        continue
                add("ERROR", "collisions", f"文字重叠：'{ta[:28]}' 与 '{tb[:28]}'（穿透 {depth:.1f} bp）")

            # 8. 文字压普通点标记 & 线穿字检查（精准豁免自身黑圈编号与裁剪斜纹）
            cx = (aa.x0 + aa.x1) * 0.5
            cy = (aa.y0 + aa.y1) * 0.5
            is_badge_text = (
                len(ta) <= 3
                and _is_light_text_color(int(sa.get("color", 0)))
                and any(
                    (br.x0 - 1.0 <= cx <= br.x1 + 1.0 and br.y0 - 1.0 <= cy <= br.y1 + 1.0)
                    for br in badge_marks
                )
            )
            if not is_badge_text:
                for m in ordinary_marks:
                    ov = aa & m
                    if not ov.is_empty and ov.get_area() > 0.35:
                        add("WARN", "collisions", f"文字压在标记点上：'{ta[:30]}' ({aa.x0:.0f}, {aa.y0:.0f}) bp")
                        break

            # 线穿字检查（跳过被确认属于斜纹框内部的斜线，除非文字本身被错误放进了斜纹框）
            text_in_hatch = _in_any_rect((cx, cy), hatch_rects_manifest, pad=0.0)
            core = pymupdf.Rect(aa.x0 + 0.8, aa.y0 + 0.8, aa.x1 - 0.8, aa.y1 - 0.8)
            if not core.is_empty and core.width > 0.6 and core.height > 0.6:
                for p_pt, q_pt, is_hatch_seg in clipped_segs:
                    if is_hatch_seg and not text_in_hatch:
                        continue
                    if _seg_hits_rect(p_pt, q_pt, core):
                        add("WARN", "collisions", f"线条穿过文字：'{ta[:30]}'")
                        break

    errors = sum(1 for lvl, _, _ in findings if lvl == "ERROR")
    warnings = sum(1 for lvl, _, _ in findings if lvl == "WARN")
    return {
        "pdf": str(pdf_path),
        "pdf_sha256": sha256_file(pdf_path),
        "facts": facts,
        "findings": [{"level": lvl, "group": grp, "message": msg} for lvl, grp, msg in findings],
        "errors": errors,
        "warnings": warnings,
        "passed": errors == 0,
    }


def main(argv: list[str] | None = None) -> int:
    tokens = load_tokens()
    default_floor = float(tokens["typography"]["sizes_bp"]["min_floor"])
    default_stroke = float(tokens["strokes_bp"]["min_floor"])

    parser = argparse.ArgumentParser(description="论文图矢量 PDF 印刷级硬门禁检查器。")
    parser.add_argument("pdf", type=pathlib.Path, help="待检查 PDF 文件路径")
    parser.add_argument("--width", type=float, default=None, help="期望 PDF 宽度（bp）")
    parser.add_argument("--tex-pt", type=float, default=None, help="期望 LaTeX 槽宽（TeX pt，自动换算为 bp）")
    parser.add_argument("--target-width", type=float, default=None, help="最终插入论文时的实际槽宽（bp，用于折算缩放字号）")
    parser.add_argument("--floor", type=float, default=default_floor, help=f"最小印刷字号下限（默认 {default_floor} bp）")
    parser.add_argument("--stroke-floor", type=float, default=default_stroke, help=f"最小线宽下限（默认 {default_stroke} bp）")
    parser.add_argument("--tol", type=float, default=0.75, help="页宽容差（默认 0.75 bp）")
    parser.add_argument("--manifest", type=pathlib.Path, default=None, help="可选对象清单 JSON（校验预期标签并白名单化序号与斜纹）")
    parser.add_argument("--allow-type3", action="store_true", help="将 Type 3 字体降级为警告而非错误")
    parser.add_argument("--allow-raster", action="store_true", help="允许以光栅照片为主体的图")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出检查结果")
    args = parser.parse_args(argv)

    expected_w = args.width
    if args.tex_pt is not None:
        expected_w = tex_pt_to_bp(args.tex_pt)

    manifest_obj = None
    if args.manifest is not None:
        if not args.manifest.is_file():
            raise SystemExit(f"错误：找不到 manifest 文件：{args.manifest}")
        manifest_obj = json.loads(args.manifest.read_text(encoding="utf-8"))

    res = check_pdf(
        pdf_path=args.pdf,
        expected_width_bp=expected_w,
        target_insert_width_bp=args.target_width,
        font_floor_bp=args.floor,
        stroke_floor_bp=args.stroke_floor,
        width_tol_bp=args.tol,
        allow_type3=args.allow_type3,
        allow_raster=args.allow_raster,
        manifest=manifest_obj,
    )

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"figcheck 报告：{res['pdf']} (sha256={res['pdf_sha256'][:12]})")
        for f in res["facts"]:
            print(f"  {f}")
        for it in res["findings"]:
            print(f"  [{it['level']:5s}] {it['group']}: {it['message']}")
        status = "通过" if res["passed"] else "未通过"
        print(f"  汇总：{status}（{res['errors']} 项错误，{res['warnings']} 项警告）")
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
