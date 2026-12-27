#!/usr/bin/env python3
"""顶会体系结构论文风格（SAFARI Utopia/Victima）Matplotlib 绘图库。

从 assets/tokens.json 单向读取色板、字号、线宽与字体栈，提供：
- 精确 PDF bp 槽宽画布（绝不使用 tight_layout 破坏槽宽）
- 四边纯黑细框 + 水平浅灰虚线网格
- 顶部外置居中黑框白底单行/双行图例
- 1.0x / 100% 红色虚线参考线、末组 GMEAN 浅灰隔离区、柱顶 90° 溢顶标注、红字 OOM 占位
- ref07 同款双层 X 轴（竖排方法名 + 横排负载名 + 延伸穿过两层标签的组分隔垂线）
- 原子矢量 PDF 写出 + 同源 3× PNG 导出 + .manifest.json 生成
"""

from __future__ import annotations

import pathlib
import sys
import tempfile
from typing import Any, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import atomic_replace_bytes, load_tokens, sha256_file, write_json_atomic  # noqa: E402


def apply_safari_style(tokens_path: pathlib.Path | str | None = None) -> dict[str, Any]:
    """根据 tokens.json 配置全局 Matplotlib 顶会体系结构样式。"""
    tok = load_tokens(tokens_path)
    sz = tok["typography"]["sizes_bp"]
    st = tok["strokes_bp"]
    pal = tok["palette"]

    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": tok["typography"]["matplotlib_sans"],
            "font.size": sz["tick_label"],
            "text.color": pal["ink"],
            "axes.edgecolor": pal["ink"],
            "axes.labelcolor": pal["ink"],
            "axes.linewidth": st["spine"],
            "axes.spines.top": True,
            "axes.spines.right": True,
            "axes.labelsize": sz["axis_label"],
            "axes.labelweight": "bold",
            "axes.titlesize": sz["module_label"],
            "axes.titleweight": "bold",
            "axes.unicode_minus": True,
            "xtick.color": pal["ink"],
            "ytick.color": pal["ink"],
            "xtick.major.width": st["spine"] * 0.85,
            "ytick.major.width": st["spine"] * 0.85,
            "xtick.major.size": 2.5,
            "ytick.major.size": 2.5,
            "xtick.major.pad": 2.2,
            "ytick.major.pad": 2.2,
            "xtick.labelsize": sz["tick_label"],
            "ytick.labelsize": sz["tick_label"],
            "legend.fontsize": sz["legend"],
            "legend.frameon": True,
            "legend.facecolor": pal["white"],
            "legend.edgecolor": pal["ink"],
            "legend.framealpha": 1.0,
            "legend.fancybox": False,
            "patch.linewidth": st["bar_edge"],
            "patch.edgecolor": pal["ink"],
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
            "figure.dpi": 72,
            "savefig.dpi": 300,
            "figure.facecolor": pal["white"],
            "savefig.facecolor": pal["white"],
        }
    )
    return tok


def create_figure(width_bp: float, height_bp: float) -> plt.Figure:
    """按精确 PDF bp 尺寸创建画布（1 inch = 72 bp）。"""
    return plt.figure(figsize=(float(width_bp) / 72.0, float(height_bp) / 72.0))


def style_axes(
    ax: plt.Axes,
    tokens: dict[str, Any],
    show_ygrid: bool = True,
    show_xgrid: bool = False,
) -> None:
    """应用四边纯黑细框与清爽浅灰水平虚线网格。"""
    st = tokens["strokes_bp"]
    pal = tokens["palette"]
    ax.set_axisbelow(True)
    for side in ("top", "bottom", "left", "right"):
        ax.spines[side].set_visible(True)
        ax.spines[side].set_color(pal["ink"])
        ax.spines[side].set_linewidth(st["spine"])
    ax.grid(False)
    if show_ygrid:
        ax.yaxis.grid(True, linestyle="--", linewidth=st["grid"], color=pal["grid_line"], zorder=0)
    if show_xgrid:
        ax.xaxis.grid(True, linestyle="--", linewidth=st["grid"], color=pal["grid_line"], zorder=0)


def add_refline(ax: plt.Axes, y: float, tokens: dict[str, Any], zorder: int = 4) -> None:
    """绘制 1.0× 或 100% 水平红色虚线基线。"""
    ax.axhline(
        y=y,
        color=tokens["palette"]["red_refline"],
        linewidth=tokens["strokes_bp"]["refline"],
        linestyle=(0, tuple(tokens["geometry_bp"]["dash_refline"])),
        zorder=zorder,
    )


def add_gmean_zone(ax: plt.Axes, x_left: float, x_right: float, tokens: dict[str, Any]) -> None:
    """在坐标轴末组铺设 GMEAN 浅灰隔离背景区。"""
    ax.axvspan(
        x_left,
        x_right,
        facecolor=tokens["palette"]["gmean_bg"],
        alpha=tokens["experiment_defaults"]["gmean_bg_alpha"],
        edgecolor="none",
        zorder=0.5,
    )


def add_highlight_zone(
    ax: plt.Axes,
    x_left: float,
    x_right: float,
    tokens: dict[str, Any],
    label: str | None = None,
    y_arrow_frac: float = 0.86,
) -> None:
    """参照 ref06 第二面板，在关键区间铺设浅橙背景并附顶部双向箭头说明。"""
    ax.axvspan(
        x_left,
        x_right,
        facecolor=tokens["palette"]["orange_light"],
        alpha=0.38,
        edgecolor="none",
        zorder=0.5,
    )
    if label:
        ylo, yhi = ax.get_ylim()
        ya = ylo + (yhi - ylo) * y_arrow_frac
        ax.annotate(
            "",
            xy=(x_right - 0.05, ya),
            xytext=(x_left + 0.05, ya),
            arrowprops=dict(arrowstyle="<->", color=tokens["palette"]["ink"], lw=0.7),
            zorder=5,
        )
        ax.text(
            (x_left + x_right) * 0.5,
            ya,
            f" {label} ",
            ha="center",
            va="center",
            fontsize=tokens["typography"]["sizes_bp"]["edge_condition"],
            style="italic",
            bbox=dict(facecolor="#FFF5EC", edgecolor="none", pad=1.0),
            zorder=6,
        )


def add_top_legend(
    ax: plt.Axes,
    labels: Sequence[str],
    colors: Sequence[str],
    tokens: dict[str, Any],
    ncol: int | None = None,
    bbox_to_anchor: tuple[float, float] = (0.5, 1.03),
    loc: str = "lower center",
    hatches: Sequence[str | None] | None = None,
) -> Any:
    """绘制顶部居中白底纯黑方框图例（参照 ref06/ref07）。"""
    handles = []
    for idx, (lab, col) in enumerate(zip(labels, colors)):
        h = hatches[idx] if hatches and idx < len(hatches) else None
        handles.append(
            Patch(
                facecolor=col,
                edgecolor=tokens["palette"]["ink"],
                linewidth=tokens["strokes_bp"]["bar_edge"],
                hatch=h,
                label=lab,
            )
        )
    leg = ax.legend(
        handles=handles,
        ncol=ncol or len(labels),
        loc=loc,
        bbox_to_anchor=bbox_to_anchor,
        frameon=True,
        fancybox=False,
        edgecolor=tokens["palette"]["ink"],
        facecolor=tokens["palette"]["white"],
        framealpha=1.0,
        handlelength=0.95,
        handleheight=0.85,
        handletextpad=0.4,
        columnspacing=1.0,
        borderpad=0.35,
        fontsize=tokens["typography"]["sizes_bp"]["legend"],
    )
    leg.get_frame().set_linewidth(tokens["experiment_defaults"]["legend_border_lw"])
    return leg


def add_overflow_label(
    ax: plt.Axes,
    x: float,
    y_top: float,
    text: str,
    tokens: dict[str, Any],
    dy_pts: float = 2.0,
) -> None:
    """对超出 Y 轴上限截断的柱体，在柱顶添加 90° 竖排真实数值标注（参照 ref06）。"""
    ax.annotate(
        text,
        xy=(x, y_top),
        xytext=(0, dy_pts),
        textcoords="offset points",
        ha="center",
        va="bottom",
        rotation=90,
        fontsize=max(tokens["typography"]["sizes_bp"]["min_floor"], 6.6),
        fontweight="bold",
        color=tokens["palette"]["ink"],
        clip_on=False,
        zorder=7,
    )


def add_oom_marker(ax: plt.Axes, x: float, y_base: float, tokens: dict[str, Any], text: str = "OOM") -> None:
    """在容量超限的柱位显式标注竖排红色 OOM，严禁静默填 0。"""
    ax.annotate(
        text,
        xy=(x, y_base),
        xytext=(0, 3.0),
        textcoords="offset points",
        ha="center",
        va="bottom",
        rotation=90,
        fontsize=max(tokens["typography"]["sizes_bp"]["min_floor"], 6.6),
        fontweight="bold",
        color=tokens["palette"]["red_alert"],
        zorder=7,
    )


def draw_two_level_xticks(
    ax: plt.Axes,
    group_centers: Sequence[float],
    group_labels: Sequence[str],
    sub_positions: Sequence[float],
    sub_labels: Sequence[str],
    group_dividers: Sequence[float],
    tokens: dict[str, Any],
    sub_y_axes: float = -0.04,
    group_y_axes: float = -0.34,
    divider_bottom_axes: float = -0.44,
    bold_last_group: bool = True,
) -> None:
    """绘制 ref07 同款双层 X 轴：上方顺时针 90° 方法名、下方水平负载名、组间垂线延伸到底。"""
    ax.set_xticks([])
    ax.tick_params(axis="x", which="both", length=0)
    trans = ax.get_xaxis_transform()
    sz_tick = tokens["typography"]["sizes_bp"]["tick_label"]
    ink = tokens["palette"]["ink"]

    for xp, lab in zip(sub_positions, sub_labels):
        ax.text(
            xp,
            sub_y_axes,
            lab,
            transform=trans,
            ha="center",
            va="top",
            rotation=270,
            fontsize=max(tokens["typography"]["sizes_bp"]["min_floor"], sz_tick - 0.3),
            fontweight="bold",
            color=ink,
            clip_on=False,
        )

    for idx, (gc, glab) in enumerate(zip(group_centers, group_labels)):
        weight = "bold" if (bold_last_group and idx == len(group_centers) - 1) else "bold"
        ax.text(
            gc,
            group_y_axes,
            glab,
            transform=trans,
            ha="center",
            va="top",
            fontsize=sz_tick,
            fontweight=weight,
            color=ink,
            clip_on=False,
        )

    for xd in group_dividers:
        ax.plot(
            [xd, xd],
            [0.0, divider_bottom_axes],
            transform=trans,
            color=ink,
            linewidth=tokens["strokes_bp"]["divider"],
            clip_on=False,
            zorder=5,
        )


def save_vector_figure(
    fig: plt.Figure,
    out_pdf: pathlib.Path | str,
    png_scale: float = 3.0,
    manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """原子写出矢量 PDF（保留固定 figsize，禁用 bbox_inches='tight'），并同步导出 PNG 与 manifest。"""
    import pymupdf

    dst_pdf = pathlib.Path(out_pdf).resolve()
    dst_png = dst_pdf.with_suffix(".png")

    with tempfile.TemporaryDirectory(prefix="paperfig-mpl-") as tmpdir:
        tmp_pdf = pathlib.Path(tmpdir) / "figure.pdf"
        fig.savefig(tmp_pdf, format="pdf")
        plt.close(fig)

        with pymupdf.open(tmp_pdf) as doc:
            rect = doc[0].rect
            pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(png_scale, png_scale), alpha=False)
            png_bytes = pix.tobytes("png")
        pdf_bytes = tmp_pdf.read_bytes()

    atomic_replace_bytes(dst_pdf, pdf_bytes)
    atomic_replace_bytes(dst_png, png_bytes)

    if manifest is not None:
        manifest_path = dst_pdf.with_suffix(".manifest.json")
        write_json_atomic(manifest_path, manifest)

    return {
        "pdf": str(dst_pdf),
        "pdf_sha256": sha256_file(dst_pdf),
        "png": str(dst_png),
        "width_bp": round(float(rect.width), 3),
        "height_bp": round(float(rect.height), 3),
    }
