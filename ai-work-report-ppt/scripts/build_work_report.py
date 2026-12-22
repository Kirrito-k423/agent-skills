#!/usr/bin/env python3
"""AI 复杂任务工作汇报 PPT 校验与双端同源渲染工具。

功能：
1. validate：校验 STAR 覆盖、核心设计配图、DFX 专页、时间线与章节 1:1 对齐、术语自注释及证据台账，
   并联动 huawei-html-ppt 校验全部页面、表格、图表与矢量图结构。
2. render：调用 huawei-html-ppt 生成离线 HTML 及可编辑 .svg/.drawio；环境具备 python-pptx 与 Pillow 时，
   由同一份 deck-model.json 构建原生可编辑 PPTX，合成华为浅色 16:9 模板封面与 Thanks 页，
   同步回写 HTML 封面/尾页/总页数/目录导读/红字高亮，并执行双端表格一致性守卫。
3. render-png：使用本机 LibreOffice (soffice) 与 pdftoppm（附动态中文字体 fontconfig）将 PPTX 逐页导出高清 PNG。
"""

from __future__ import annotations

import argparse
import base64
import copy
import html as html_lib
import json
import math
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

REQUIRED_STAR_KEYS = (
    "situation_slides",
    "task_slides",
    "action_design_slides",
    "action_decision_slides",
    "result_slides",
    "dfx_slides",
    "timeline_slides",
)

VALID_DFX_STATUS = {"已落地", "部分落地", "预留扩展", "未覆盖"}

DEFENSIVE_PHRASES = (
    "仅供参考",
    "仅做初步尝试",
    "受限于时间",
    "由于时间有限",
    "我们并不声称",
    "抛砖引玉",
    "可能在一定程度上",
)

# 无需在术语表强制解释的极常见通用缩写或品牌词
COMMON_ACRONYMS = {
    "AI",
    "HUAWEI",
    "PPT",
    "PPTX",
    "HTML",
    "CSS",
    "PNG",
    "PDF",
    "SVG",
    "URL",
    "UTF",
    "HTTP",
    "HTTPS",
    "YAML",
    "JSON",
    "XML",
    "CLI",
    "DPI",
    "EMU",
    "CPU",
    "GPU",
    "NPU",
    "RAM",
    "SSD",
    "HDD",
    "HBM",
    "RGB",
    "SHA",
    "GIT",
    "MAC",
    "OS",
}


class ChineseArgumentParser(argparse.ArgumentParser):
    """提供全中文命令行帮助与报错提示。"""

    def format_usage(self) -> str:
        return super().format_usage().replace("usage: ", "用法：", 1)

    def format_help(self) -> str:
        return super().format_help().replace("usage: ", "用法：", 1)

    def error(self, message: str) -> None:
        replacements = (
            ("the following arguments are required:", "缺少必需参数："),
            ("unrecognized arguments:", "无法识别的参数："),
            ("expected one argument", "需要一个参数值"),
            ("invalid choice:", "无效选项："),
            ("choose from", "可选值："),
            ("argument ", "参数 "),
        )
        for src, dst in replacements:
            message = message.replace(src, dst)
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: 错误：{message}\n")


def locate_huawei_ppt_dir(explicit: str | None = None) -> Path:
    """按优先级自动探测本机 huawei-html-ppt 根目录（不硬编码业务路径）。"""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    env_dir = os.environ.get("HUAWEI_HTML_PPT_DIR")
    if env_dir:
        candidates.append(Path(env_dir).expanduser())
    codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser()
    candidates.extend(
        [
            codex_home / "skills" / "huawei-html-ppt",
            Path.home() / ".agents" / "skills" / "huawei-html-ppt",
            Path.home() / ".local" / "share" / "codex-local" / "agent-skills-huawei-html-ppt" / "huawei-html-ppt",
        ]
    )
    for cand in candidates:
        resolved = cand.resolve() if cand.exists() else cand
        if (resolved / "scripts" / "ppt.py").is_file():
            return resolved
    raise FileNotFoundError(
        "未找到本机 huawei-html-ppt Skill 目录。请通过 --huawei-ppt-dir 或环境变量 HUAWEI_HTML_PPT_DIR 指定路径。"
    )


def _load_huawei_ppt_module(huawei_dir: Path):
    scripts_dir = str((huawei_dir / "scripts").resolve())
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import ppt as huawei_ppt  # type: ignore

    return huawei_ppt


def _slide_has_visual(slide: dict[str, Any], allow_chart: bool = True) -> bool:
    allowed = {"diagram", "image", "chart"} if allow_chart else {"diagram", "image"}
    for panel in slide.get("panels", []):
        for block in panel.get("blocks", []):
            if block.get("type") in allowed:
                return True
    for topic in slide.get("topics", []):
        if "diagram" in topic or "image" in topic:
            return True
    return False


def _collect_slide_visible_text(slide: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("title", "conclusion"):
        val = slide.get(key)
        if isinstance(val, str):
            parts.append(val)
        elif isinstance(val, list):
            parts.extend(str(v) for v in val)
    for panel in slide.get("panels", []):
        if panel.get("title"):
            parts.append(str(panel["title"]))
        for block in panel.get("blocks", []):
            kind = block.get("type")
            if kind in ("text", "heading"):
                parts.append(str(block.get("text", "")))
            elif kind == "bullets":
                parts.extend(str(x) for x in block.get("items", []))
            elif kind == "table":
                parts.extend(str(x) for x in block.get("headers", []))
                for row in block.get("rows", []):
                    parts.extend(str(x) for x in row)
            elif kind == "diagram":
                for elem in block.get("data", {}).get("elements", []):
                    if elem.get("type") == "text":
                        parts.append(str(elem.get("text", "")))
    return "\n".join(parts)


def validate_work_report(request: dict[str, Any], huawei_dir: Path) -> dict[str, Any]:
    """执行 AI 工作汇报 PPT 契约门禁与 huawei-html-ppt 双重校验。"""
    errors: list[str] = []
    warnings: list[str] = []

    deck = request.get("deck")
    if not isinstance(deck, dict):
        return {"ok": False, "errors": ["request.json 缺少有效的 deck 对象"], "warnings": []}

    style = deck.get("style") or request.get("style")
    slides = deck.get("slides", [])
    if not isinstance(slides, list) or not slides:
        return {"ok": False, "errors": ["deck.slides 不能为空"], "warnings": []}

    if style == "insight-analysis":
        pass
    elif style == "technical-project":
        for idx, slide in enumerate(slides, 1):
            if slide.get("header_mode") != "conclusion":
                errors.append(
                    f"正文第 {idx} 页使用 technical-project 时须设置 header_mode='conclusion' 以保留红色“分析/结论”栏"
                )
    else:
        errors.append("deck.style 须为 'insight-analysis'（推荐）或统一结论栏的 'technical-project'")

    meta = deck.get("work_report_meta") or request.get("work_report_meta")
    if not isinstance(meta, dict):
        errors.append("缺少 deck.work_report_meta 元数据对象（STAR、阶段、DFX、术语表与证据台账）")
        meta = {}

    if meta:
        for req_str in ("task_name", "audience"):
            if not isinstance(meta.get(req_str), str) or not meta[req_str].strip():
                errors.append(f"work_report_meta.{req_str} 不能为空")

        if meta.get("execution_decoupled") is False:
            warnings.append("work_report_meta.execution_decoupled 为 false：建议在主任务完成后由独立复盘汇报子代理整理以防分散主任务能力")

        # 1. 校验 STAR + DFX + 时间线覆盖
        star = meta.get("star_coverage")
        n_slides = len(slides)
        if not isinstance(star, dict):
            errors.append("work_report_meta 缺少 star_coverage 映射")
        else:
            for key in REQUIRED_STAR_KEYS:
                idxs = star.get(key)
                if not isinstance(idxs, list) or not idxs:
                    errors.append(f"star_coverage.{key} 必须是非空的正文页码列表")
                    continue
                for idx in idxs:
                    if type(idx) is not int or not (1 <= idx <= n_slides):
                        errors.append(f"star_coverage.{key} 包含越界正文页码：{idx}（有效范围 1..{n_slides}）")

            for idx in star.get("action_design_slides", []):
                if type(idx) is int and 1 <= idx <= n_slides:
                    if not _slide_has_visual(slides[idx - 1], allow_chart=True):
                        errors.append(f"核心设计页（正文第 {idx} 页）缺少逻辑图/架构图/插图，严禁纯文字堆砌")

            for idx in star.get("timeline_slides", []):
                if type(idx) is int and 1 <= idx <= n_slides:
                    if not _slide_has_visual(slides[idx - 1], allow_chart=False):
                        errors.append(f"全景时间线页（正文第 {idx} 页）缺少时间线矢量图或插图")

        # 2. 校验阶段与目录一级章节 1:1 对齐
        phases = meta.get("phases")
        chapters = (request.get("frontmatter") or {}).get("chapters", [])
        if not isinstance(phases, list) or not phases:
            errors.append("work_report_meta.phases 必须为非空阶段列表")
        else:
            for i, ph in enumerate(phases, 1):
                if not isinstance(ph, dict):
                    errors.append(f"work_report_meta.phases[{i}] 必须是对象")
                    continue
                for field in ("chapter_title", "stage_goal", "difficulty", "milestone"):
                    if not isinstance(ph.get(field), str) or not ph[field].strip():
                        errors.append(f"work_report_meta.phases[{i}] 缺少非空字段 {field}")
                if ph.get("chapter_index") != i:
                    errors.append(f"work_report_meta.phases[{i}].chapter_index 应为 {i}")
            if chapters:
                if len(phases) != len(chapters):
                    errors.append(
                        f"时间线阶段数（{len(phases)}）与目录一级章节数（{len(chapters)}）不一致，须严格 1:1 对齐"
                    )
                else:
                    for i, (ph, ch) in enumerate(zip(phases, chapters), 1):
                        if str(ph.get("chapter_title", "")).strip() != str(ch.get("title", "")).strip():
                            errors.append(
                                f"第 {i} 阶段标题不一致：时间线='{ph.get('chapter_title')}' vs 目录='{ch.get('title')}'"
                            )

        # 3. 校验 DFX 维度清单
        dfx_list = meta.get("dfx_dimensions")
        if not isinstance(dfx_list, list) or len(dfx_list) < 3:
            errors.append("work_report_meta.dfx_dimensions 至少需包含 3 个具体的 DFX 质量维度")
        else:
            seen_dims: set[str] = set()
            for i, item in enumerate(dfx_list, 1):
                if not isinstance(item, dict):
                    errors.append(f"dfx_dimensions[{i}] 必须是对象")
                    continue
                dim = str(item.get("dimension", "")).strip()
                status = str(item.get("status", "")).strip()
                summary = str(item.get("summary", "")).strip()
                if not dim:
                    errors.append(f"dfx_dimensions[{i}] 缺少 dimension")
                elif dim in seen_dims:
                    errors.append(f"dfx_dimensions 存在重复维度：{dim}")
                else:
                    seen_dims.add(dim)
                if status not in VALID_DFX_STATUS:
                    errors.append(f"dfx_dimensions[{i}].status 无效（{status}），允许值：{sorted(VALID_DFX_STATUS)}")
                if not summary:
                    errors.append(f"dfx_dimensions[{i}] 缺少 summary 说明")

        # 4. 校验术语自注释词表
        glossary = meta.get("glossary")
        glossary_terms: set[str] = set()
        if not isinstance(glossary, list) or not glossary:
            errors.append("work_report_meta.glossary 不能为空，须登记本汇报涉及的术语与大白话释义")
        else:
            for i, g in enumerate(glossary, 1):
                if not isinstance(g, dict):
                    errors.append(f"glossary[{i}] 必须是对象")
                    continue
                term = str(g.get("term", "")).strip()
                plain = str(g.get("plain_zh", "")).strip()
                if not term or not plain:
                    errors.append(f"glossary[{i}] 须同时提供非空 term 与 plain_zh")
                else:
                    glossary_terms.add(term.upper())

        # 5. 校验实证来源台账
        evidence = meta.get("evidence_sources")
        if not isinstance(evidence, list) or not evidence:
            errors.append("work_report_meta.evidence_sources 不能为空，须记录真实可查的事实依据")
        else:
            for i, ev in enumerate(evidence, 1):
                if not isinstance(ev, dict):
                    errors.append(f"evidence_sources[{i}] 必须是对象")
                    continue
                for f_key in ("id", "type", "ref"):
                    if not isinstance(ev.get(f_key), str) or not ev[f_key].strip():
                        errors.append(f"evidence_sources[{i}] 缺少非空字段 {f_key}")
                if type(ev.get("verified")) is not bool:
                    errors.append(f"evidence_sources[{i}].verified 必须为布尔值")

        # 6. 正文质量告警检查（防御性写作、未解释缩写、标题长度、表格行数）
        all_text_parts: list[str] = []
        for idx, slide in enumerate(slides, 1):
            stext = _collect_slide_visible_text(slide)
            all_text_parts.append(stext)
            title = str(slide.get("title", ""))
            if len(title) > 34:
                warnings.append(f"正文第 {idx} 页标题偏长（{len(title)} 字），建议压缩至 34 字以内以防双行拥挤")
            for phrase in DEFENSIVE_PHRASES:
                if phrase in stext:
                    warnings.append(f"正文第 {idx} 页包含防御性措辞“{phrase}”，建议改为直接陈述事实或适用边界")
            for panel in slide.get("panels", []):
                for block in panel.get("blocks", []):
                    if block.get("type") == "table" and len(block.get("rows", [])) > 6:
                        warnings.append(
                            f"正文第 {idx} 页表格含 {len(block['rows'])} 行数据（建议 ≤ 6 行以保证投影字号清晰）"
                        )

        full_text = "\n".join(all_text_parts)
        acronyms = sorted(set(re.findall(r"\b[A-Z]{3,6}\b", full_text)))
        unexplained: list[str] = []
        for acr in acronyms:
            if acr in COMMON_ACRONYMS or acr in glossary_terms:
                continue
            inline_pat = re.compile(rf"(?:{re.escape(acr)}\s*[（(]|[（(][^）)\n]{{0,18}}{re.escape(acr)})")
            if not inline_pat.search(full_text):
                unexplained.append(acr)
        if unexplained:
            warnings.append(
                f"以下英文缩写未在 glossary 登记且正文旁未见括号中文注释，建议补充自注释：{', '.join(unexplained)}"
            )

    # 7. 联动 huawei-html-ppt 原生结构与图元校验
    huawei_ppt = _load_huawei_ppt_module(huawei_dir)
    try:
        planning = huawei_ppt.plan(request)
        resolved = huawei_ppt.resolved_deck(request, planning)
        hw_val = huawei_ppt.validate(resolved)
        errors.extend(f"[huawei-html-ppt] {e}" for e in hw_val.get("errors", []))
        warnings.extend(f"[huawei-html-ppt] {w}" for w in hw_val.get("warnings", []))
        assembled_slide_count = len(resolved.get("slides", []))
    except Exception as exc:
        errors.append(f"[huawei-html-ppt] 规划或结构装配失败：{exc}")
        assembled_slide_count = 0

    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "content_slides": len(slides),
            "assembled_slides_before_thanks": assembled_slide_count,
            "total_slides_with_thanks": assembled_slide_count + 1 if assembled_slide_count else 0,
            "huawei_ppt_dir": str(huawei_dir),
        },
    }


def _find_binary(names: list[str], extra_paths: list[str]) -> str | None:
    for name in names:
        hit = shutil.which(name)
        if hit:
            return hit
    for p in extra_paths:
        if Path(p).is_file() and os.access(p, os.X_OK):
            return p
    return None


def _discover_font_dirs() -> list[str]:
    candidates = [
        "/System/Library/Fonts",
        "/System/Library/Fonts/Supplemental",
        "/System/Library/AssetsV2/com_apple_MobileAsset_Font7",
        "/Library/Fonts",
        str(Path.home() / "Library/Fonts"),
        "/usr/share/fonts",
        "/usr/local/share/fonts",
        str(Path.home() / ".local/share/fonts"),
    ]
    return [d for d in candidates if Path(d).is_dir()]


def _build_fontconfig(tmp_dir: Path) -> Path:
    dirs = _discover_font_dirs()
    dir_xml = "\n".join(f"  <dir>{d}</dir>" for d in dirs)
    cache_dir = tmp_dir / "fc-cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    conf = f"""<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig>
{dir_xml}
  <alias>
    <family>Microsoft YaHei</family>
    <prefer>
      <family>Microsoft YaHei</family>
      <family>PingFang SC</family>
      <family>Noto Sans CJK SC</family>
      <family>Heiti SC</family>
      <family>WenQuanYi Micro Hei</family>
      <family>Songti SC</family>
    </prefer>
  </alias>
  <alias>
    <family>微软雅黑</family>
    <prefer>
      <family>PingFang SC</family>
      <family>Noto Sans CJK SC</family>
      <family>Heiti SC</family>
    </prefer>
  </alias>
  <alias>
    <family>sans-serif</family>
    <prefer>
      <family>PingFang SC</family>
      <family>Noto Sans CJK SC</family>
      <family>Heiti SC</family>
    </prefer>
  </alias>
  <cachedir>{cache_dir}</cachedir>
</fontconfig>
"""
    conf_path = tmp_dir / "fonts.conf"
    conf_path.write_text(conf, encoding="utf-8")
    return conf_path


def render_pptx_to_pngs(pptx_path: Path, output_dir: Path, dpi: int = 144) -> list[Path]:
    """将 PPTX 逐页导出高清 PNG（附动态中文字体配置防无头渲染乱码/空白）。"""
    home = Path.home()
    soffice = _find_binary(
        ["soffice", "libreoffice"],
        [
            "/Applications/LibreOffice.app/Contents/MacOS/soffice",
            str(home / ".cache/codex-runtimes/codex-primary-runtime/dependencies/bin/override/soffice"),
        ],
    )
    pdftoppm = _find_binary(
        ["pdftoppm"],
        [
            "/opt/homebrew/bin/pdftoppm",
            "/usr/local/bin/pdftoppm",
            str(home / ".cache/codex-runtimes/codex-primary-runtime/dependencies/bin/override/pdftoppm"),
        ],
    )
    if not soffice:
        raise RuntimeError("未检测到 LibreOffice (soffice)，无法将 PPTX 渲染为 PNG")
    if not pdftoppm:
        raise RuntimeError("未检测到 pdftoppm，无法将 PDF 转为逐页 PNG")

    output_dir.mkdir(parents=True, exist_ok=True)
    for old in output_dir.glob("slide-*.png"):
        old.unlink()

    with tempfile.TemporaryDirectory(prefix="ai-work-report-render-") as tmp:
        tmp_path = Path(tmp)
        fc_conf = _build_fontconfig(tmp_path)
        lo_profile = tmp_path / "lo-profile"
        env = os.environ.copy()
        env["FONTCONFIG_FILE"] = str(fc_conf)

        res = subprocess.run(
            [
                soffice,
                "--headless",
                f"-env:UserInstallation=file://{lo_profile}",
                "--convert-to",
                "pdf",
                "--outdir",
                str(tmp_path),
                str(pptx_path),
            ],
            env=env,
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(f"LibreOffice 导出 PDF 失败：{res.stderr or res.stdout}")
        pdfs = list(tmp_path.glob("*.pdf"))
        if not pdfs:
            raise RuntimeError("LibreOffice 未输出 PDF 文件")

        res2 = subprocess.run(
            [pdftoppm, "-png", "-r", str(dpi), str(pdfs[0]), str(output_dir / "slide")],
            capture_output=True,
            text=True,
        )
        if res2.returncode != 0:
            raise RuntimeError(f"pdftoppm 转图失败：{res2.stderr or res2.stdout}")

    pngs = sorted(output_dir.glob("slide-*.png"))
    if not pngs:
        raise RuntimeError("未生成任何 PNG 预览页")
    return pngs


def _build_slide_highlight_map(deck: dict[str, Any]) -> dict[int, set[str]]:
    """将按正文页编号声明的 table_highlights 映射为装配后的最终幻灯片页码。"""
    raw = deck.get("table_highlights")
    if not isinstance(raw, dict):
        return {}
    by_content_idx: dict[int, set[str]] = {}
    for k, vals in raw.items():
        try:
            ci = int(k)
        except (TypeError, ValueError):
            continue
        if isinstance(vals, list):
            by_content_idx[ci] = {re.sub(r"\s+", "", str(v)) for v in vals if str(v).strip()}

    result: dict[int, set[str]] = {}
    content_counter = 0
    for final_idx, slide in enumerate(deck.get("slides", []), 1):
        if slide.get("role") in ("cover", "agenda"):
            continue
        content_counter += 1
        if content_counter in by_content_idx:
            result[final_idx] = by_content_idx[content_counter]
    return result


def _parse_agenda_summaries(deck: dict[str, Any]) -> dict[int, str]:
    raw = deck.get("agenda_summaries")
    if not isinstance(raw, dict):
        return {}
    out: dict[int, str] = {}
    for k, v in raw.items():
        try:
            out[int(k)] = str(v)
        except (TypeError, ValueError):
            continue
    return out


def _polish_html_document(
    html_path: Path,
    deck: dict[str, Any],
    total_pages: int,
    cover_png: Path | None = None,
    thanks_png: Path | None = None,
) -> None:
    """将目录导读、数据驱动红字高亮、图表面板紧凑排版以及模板封面/Thanks 同步写入 HTML。"""
    doc = html_path.read_text(encoding="utf-8")
    old_total = len(deck.get("slides", []))
    if total_pages != old_total:
        doc = re.sub(
            rf"(\d{{2}}) / {old_total:02d}(　 Huawei Confidential)",
            rf"\1 / {total_pages:02d}\2",
            doc,
        )

    if cover_png and cover_png.is_file():
        cover_b64 = base64.b64encode(cover_png.read_bytes()).decode("ascii")
        cover_article = (
            '<article class="slide template-bookend" data-slide="1" data-layout="insight-cover" '
            'style="padding:0;background:#fff">'
            f'<img alt="封面：{html_lib.escape(deck["title"], quote=True)}" '
            f'src="data:image/png;base64,{cover_b64}" '
            'style="width:100%;height:100%;object-fit:contain;display:block"></article>'
        )
        doc = re.sub(
            r'<article class="slide report-cover" data-slide="1"[^>]*>.*?</article>',
            cover_article,
            doc,
            count=1,
            flags=re.S,
        )

    if thanks_png and thanks_png.is_file():
        thanks_b64 = base64.b64encode(thanks_png.read_bytes()).decode("ascii")
        thanks_article = (
            f'<article class="slide template-bookend" data-slide="{total_pages}" data-layout="closing" '
            'style="padding:0;background:#fff">'
            f'<img alt="Thank you." src="data:image/png;base64,{thanks_b64}" '
            'style="width:100%;height:100%;object-fit:contain;display:block"></article>'
        )
        doc = doc.replace("</main>", thanks_article + "</main>", 1)

    chapter_lbl = html_lib.escape(str(deck.get("chapter", "AI 工作汇报")))
    doc = re.sub(
        r'(<article class="slide report-agenda"[^>]*>)',
        rf'\1<span class="agenda-eyebrow" data-native-text>{chapter_lbl}</span>',
        doc,
    )
    sub_hints = _parse_agenda_summaries(deck)
    for ch_idx, sub_txt in sub_hints.items():
        num_str = f"{ch_idx:02d}"
        pat = (
            rf'(<span class="agenda-number"[^>]*>{num_str}</span>'
            r'<span class="agenda-title"[^>]*>.*?</span>'
            r'<span class="agenda-pages"[^>]*>.*?</span>)(</li>)'
        )
        rep = rf'\1<span class="agenda-sub" data-native-text>{html_lib.escape(sub_txt)}</span>\2'
        doc = re.sub(pat, rep, doc)

    hl_map = _build_slide_highlight_map(deck)

    def highlight_slide_tds(match: re.Match[str]) -> str:
        art = match.group(0)
        sn = int(match.group(1))
        toks = hl_map.get(sn)
        if not toks:
            return art

        def repl_td(tm: re.Match[str]) -> str:
            attrs, inner = tm.group(1), tm.group(2)
            plain = html_lib.unescape(re.sub(r"<[^>]+>", "", inner))
            norm = re.sub(r"\s+", "", plain)
            if norm in toks:
                return f'<td{attrs} style="color:#C00000;font-weight:700">{inner}</td>'
            return tm.group(0)

        return re.sub(r"<td([^>]*)>(.*?)</td>", repl_td, art, flags=re.S)

    doc = re.sub(r'<article[^>]*data-slide="(\d+)"[^>]*>.*?</article>', highlight_slide_tds, doc, flags=re.S)

    extra_css = (
        "\n/* AI 工作汇报 PPT 增强版式：矢量图伸缩、紧凑表、目录导读与表后安全间距 */\n"
        ".diagram-panel { display: flex; flex-direction: column; padding: 16px 12px 10px !important; }\n"
        ".diagram-panel svg { flex: 1 1 0; min-height: 0; width: 100%; height: 100%; }\n"
        ".table-wrap + p, .table-wrap + ul { margin-top: 14px !important; }\n"
        ".compact-table .finding { font-size: 14.5px; margin: 4px 0 8px; line-height: 1.4; }\n"
        ".compact-table th, .compact-table td { padding: 6px 7px; font-size: 13.8px; line-height: 1.34; }\n"
        ".compact-table p, .compact-table li { font-size: 14px; line-height: 1.4; margin: 5px 0; }\n"
        ".compact-table .note { font-size: 12.8px; color: #595959; }\n"
        ".compact-table h3 { font-size: 15.2px; margin: 7px 0 4px; color: #C00000; }\n"
        ".report-agenda { position: relative; }\n"
        ".report-agenda .agenda-eyebrow { position: absolute; top: 10px; right: 40px; font-size: 12px; color: #7A7F87; }\n"
        ".report-chapters li { display: grid !important; grid-template-columns: 76px 1fr auto; column-gap: 16px; row-gap: 6px; align-items: baseline; padding: 14px 0 !important; }\n"
        ".report-chapters li .agenda-sub { grid-column: 2 / 4; font-size: 15px; font-weight: 400; color: #666666; line-height: 1.4; }\n"
        ".report-chapters li.agenda-completed .agenda-sub { color: #B4B8BF; }\n"
    )
    doc = doc.replace("</style>", extra_css + "\n</style>", 1)
    html_path.write_text(doc, encoding="utf-8")


def _verify_pptx_vs_html_tables(pptx_path: Path, html_path: Path) -> int:
    """回归守卫：逐格核对最终 PPTX XML 与最终 HTML 的全部表格单元格 100% 一致。"""
    ns_a = "http://schemas.openxmlformats.org/drawingml/2006/main"
    ns_p = "http://schemas.openxmlformats.org/presentationml/2006/main"
    ns_r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    with zipfile.ZipFile(pptx_path, "r") as zf:
        pres = ET.fromstring(zf.read("ppt/presentation.xml"))
        prels = ET.fromstring(zf.read("ppt/_rels/presentation.xml.rels"))
        rid_to_tgt = {r.get("Id"): r.get("Target") for r in prels}
        pptx_cells: list[tuple[int, str]] = []
        for s_idx, sid in enumerate(pres.findall(f".//{{{ns_p}}}sldId"), 1):
            rid = sid.get(f"{{{ns_r}}}id")
            tgt = rid_to_tgt[rid]
            part = tgt.lstrip("/") if tgt.startswith("/") else posixpath.normpath(posixpath.join("ppt", tgt))
            root = ET.fromstring(zf.read(part))
            for tbl in root.findall(f".//{{{ns_a}}}tbl"):
                for tr in tbl.findall(f"{{{ns_a}}}tr"):
                    for tc in tr.findall(f"{{{ns_a}}}tc"):
                        txt = "".join(t.text or "" for t in tc.findall(f".//{{{ns_a}}}t"))
                        pptx_cells.append((s_idx, re.sub(r"\s+", "", txt)))

    html_doc = html_path.read_text(encoding="utf-8")
    html_cells: list[tuple[int, str]] = []
    for m in re.finditer(r'<article[^>]*data-slide="(\d+)"[^>]*>(.*?)</article>', html_doc, re.S):
        sn = int(m.group(1))
        for cm in re.finditer(r"<t[hd][^>]*>(.*?)</t[hd]>", m.group(2), re.S):
            plain = html_lib.unescape(re.sub(r"<[^>]+>", "", cm.group(1)))
            html_cells.append((sn, re.sub(r"\s+", "", plain)))

    if len(pptx_cells) != len(html_cells):
        raise RuntimeError(f"双端表格单元格数量不一致：PPTX={len(pptx_cells)} vs HTML={len(html_cells)}")
    mismatches = [(i, a, b) for i, (a, b) in enumerate(zip(pptx_cells, html_cells)) if a != b]
    if mismatches:
        raise RuntimeError(f"双端表格单元格内容存在偏差（前 5 处）：{mismatches[:5]}")
    return len(pptx_cells)


def _build_native_pptx(
    deck: dict[str, Any],
    huawei_dir: Path,
    output_pptx: Path,
    author: str,
    date_str: str,
    department: str | None = None,
    template_path: Path | None = None,
) -> int:
    """由 deck-model.json 1:1 构建原生可编辑 PPTX，并合成华为授权封面与 Thanks 页。"""
    from PIL import Image  # type: ignore
    from pptx import Presentation  # type: ignore
    from pptx.dml.color import RGBColor  # type: ignore
    from pptx.enum.shapes import MSO_SHAPE  # type: ignore
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN  # type: ignore
    from pptx.oxml import parse_xml  # type: ignore
    from pptx.oxml.ns import nsdecls, qn  # type: ignore
    from pptx.util import Emu, Pt  # type: ignore

    logo_path = huawei_dir / "assets" / "huawei-logo.png"
    tpl_path = template_path or (huawei_dir / "assets" / "templates" / "huawei-light-16-9.pptx")
    if not tpl_path.is_file():
        raise FileNotFoundError(f"未找到华为授权模板文件：{tpl_path}")

    slide_w_emu = 12196763
    slide_h_emu = 6858000
    px_x = slide_w_emu / 1280.0
    px_y = slide_h_emu / 720.0

    brand_red = RGBColor(0xC0, 0x00, 0x00)
    ink = RGBColor(0x1D, 0x1D, 0x1A)
    dark_gray = RGBColor(0x33, 0x33, 0x33)
    body_gray = RGBColor(0x44, 0x44, 0x44)
    muted = RGBColor(0x66, 0x66, 0x66)
    completed_gray = RGBColor(0xAA, 0xAA, 0xAA)
    page_num_gray = RGBColor(0x77, 0x77, 0x77)
    panel_bg = RGBColor(0xF2, 0xF4, 0xF6)
    line_gray = RGBColor(0xAE, 0xB8, 0xC0)
    white = RGBColor(0xFF, 0xFF, 0xFF)
    font_family = "Microsoft YaHei"

    def ex(px: float) -> Emu:
        return Emu(int(round(px * px_x)))

    def ey(px: float) -> Emu:
        return Emu(int(round(px * px_y)))

    def hex_to_rgb(hx: Any, default: RGBColor | None = ink) -> RGBColor | None:
        if not hx or str(hx).lower() == "none":
            return None
        s = str(hx).strip().lstrip("#")
        if len(s) == 3:
            s = "".join(c * 2 for c in s)
        if len(s) != 6:
            return default
        return RGBColor(int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))

    def set_run_font(run, size_pt: float, color: RGBColor = ink, bold: bool = False) -> None:
        run.font.name = font_family
        run.font.size = Pt(size_pt)
        run.font.bold = bold
        run.font.color.rgb = color
        rpr = run._r.get_or_add_rPr()
        for tag in ("a:latin", "a:ea", "a:cs"):
            el = rpr.find(qn(tag))
            if el is None:
                rpr.append(parse_xml(f'<{tag} {nsdecls("a")} typeface="{font_family}"/>'))
            else:
                el.set("typeface", font_family)

    def set_line_spacing(p, ratio: float = 1.22, space_after_pt: float = 0, space_before_pt: float = 0) -> None:
        ppr = p._p.get_or_add_pPr()
        for old in list(ppr):
            if old.tag.endswith(("lnSpc", "spcBef", "spcAft")):
                ppr.remove(old)
        ppr.append(parse_xml(f'<a:lnSpc {nsdecls("a")}><a:spcPct val="{int(round(ratio * 100000))}"/></a:lnSpc>'))
        if space_before_pt:
            ppr.append(parse_xml(f'<a:spcBef {nsdecls("a")}><a:spcPts val="{int(round(space_before_pt * 100))}"/></a:spcBef>'))
        if space_after_pt:
            ppr.append(parse_xml(f'<a:spcAft {nsdecls("a")}><a:spcPts val="{int(round(space_after_pt * 100))}"/></a:spcAft>'))

    def strip_shadow(sh) -> None:
        sh.shadow.inherit = False
        sppr = sh._element.spPr
        for el in list(sppr):
            if el.tag.endswith("effectLst"):
                sppr.remove(el)
        sppr.append(parse_xml(f'<a:effectLst {nsdecls("a")}/>'))
        style = sh._element.find(qn("p:style"))
        if style is not None:
            eff = style.find(qn("a:effectRef"))
            if eff is not None:
                eff.set("idx", "0")

    def style_line(sh, stroke_rgb: RGBColor | None, width_pt: float = 0.9, dash: bool = False, arrow: bool = False) -> None:
        if stroke_rgb is None:
            sh.line.fill.background()
            return
        sh.line.color.rgb = stroke_rgb
        sh.line.width = Pt(max(0.45, width_pt))
        ln = sh._element.spPr.find(qn("a:ln"))
        if ln is not None:
            for old in list(ln):
                if old.tag.endswith(("prstDash", "tailEnd")):
                    ln.remove(old)
            if dash:
                ln.append(parse_xml(f'<a:prstDash {nsdecls("a")} val="dash"/>'))
            if arrow:
                ln.append(parse_xml(f'<a:tailEnd {nsdecls("a")} type="triangle" w="med" len="med"/>'))

    def add_rect(slide, x, y, w, h, fill=None, border=None, border_pt=0.75, dash=False, rounded=False):
        st = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
        sh = slide.shapes.add_shape(st, ex(x), ey(y), ex(w), ey(h))
        if rounded and len(sh.adjustments) > 0:
            sh.adjustments[0] = 0.04
        strip_shadow(sh)
        if fill is None:
            sh.fill.background()
        else:
            sh.fill.solid()
            sh.fill.fore_color.rgb = fill
        style_line(sh, border, width_pt=border_pt, dash=dash, arrow=False)
        return sh

    def add_textbox(
        slide,
        x,
        y,
        w,
        h,
        text,
        size_pt,
        color=ink,
        bold=False,
        align=PP_ALIGN.LEFT,
        valign=MSO_ANCHOR.TOP,
        line_spacing=1.24,
        margins=(0, 0, 0, 0),
        fill=None,
        word_wrap=True,
    ):
        tb = slide.shapes.add_textbox(ex(x), ey(y), ex(w), ey(h))
        if fill is not None:
            tb.fill.solid()
            tb.fill.fore_color.rgb = fill
        tf = tb.text_frame
        tf.clear()
        tf.word_wrap = word_wrap
        tf.vertical_anchor = valign
        tf.margin_left = ex(margins[0])
        tf.margin_top = ey(margins[1])
        tf.margin_right = ex(margins[2])
        tf.margin_bottom = ey(margins[3])
        for i, ln in enumerate(str(text).split("\n")):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            set_line_spacing(p, ratio=line_spacing)
            r = p.add_run()
            r.text = ln
            set_run_font(r, size_pt, color=color, bold=bold)
        return tb

    def est_lines(text: str, box_w: float, size_pt: float) -> int:
        fpx = size_pt * 1.333
        avail = max(36.0, box_w - 8.0)
        tot = 0
        for para in str(text).split("\n"):
            if not para:
                tot += 1
                continue
            w = sum(fpx * (1.13 if ord(ch) > 127 else 0.63) for ch in para)
            tot += max(1, int(math.ceil(w / avail)))
        return tot

    def est_line_w(text: str, font_px: float) -> float:
        return max(
            (sum(font_px * (1.06 if ord(ch) > 127 else 0.60) for ch in para) for para in str(text).split("\n")),
            default=0.0,
        )

    def set_cell_borders(cell, hex_color: str = "AEB8C0", width_pt: float = 0.55) -> None:
        tcpr = cell._tc.get_or_add_tcPr()
        w_emu = int(round(width_pt * 12700))
        for edge in ("lnL", "lnR", "lnT", "lnB"):
            old = tcpr.find(qn(f"a:{edge}"))
            if old is not None:
                tcpr.remove(old)
            tcpr.append(
                parse_xml(
                    f'<a:{edge} {nsdecls("a")} w="{w_emu}" cap="flat" cmpd="sng" algn="ctr">'
                    f'<a:solidFill><a:srgbClr val="{hex_color}"/></a:solidFill>'
                    f'<a:prstDash val="solid"/></a:{edge}>'
                )
            )

    def fill_cell(cell, text, size_pt, color=ink, bold=False, bg=white, pad=(5.0, 3.4, 5.0, 3.4)):
        cell.fill.solid()
        cell.fill.fore_color.rgb = bg
        set_cell_borders(cell)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = ex(pad[0])
        cell.margin_top = ey(pad[1])
        cell.margin_right = ex(pad[2])
        cell.margin_bottom = ey(pad[3])
        tf = cell.text_frame
        tf.clear()
        tf.word_wrap = True
        for i, ln in enumerate(str(text).split("\n")):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = PP_ALIGN.LEFT
            set_line_spacing(p, ratio=1.15)
            r = p.add_run()
            r.text = ln
            set_run_font(r, size_pt, color=color, bold=bold)

    def add_footer(slide, page_num: int, total_pages: int) -> None:
        add_textbox(
            slide,
            40,
            684,
            440,
            24,
            f"{page_num:02d} / {total_pages:02d}　 Huawei Confidential",
            size_pt=8.5,
            color=muted,
            valign=MSO_ANCHOR.MIDDLE,
        )
        if logo_path.is_file():
            im = Image.open(logo_path)
            lw, lh = im.size
            th = 24.0
            tw = th * lw / lh
            slide.shapes.add_picture(str(logo_path), ex(1240 - tw), ey(683), width=ex(tw), height=ey(th))

    def add_notes(slide, notes_obj: Any) -> None:
        if not notes_obj:
            return
        tf = slide.notes_slide.notes_text_frame
        tf.clear()
        if isinstance(notes_obj, dict):
            tf.text = "\n".join(f"{k}: {v}" for k, v in notes_obj.items())
        else:
            tf.text = str(notes_obj)

    def render_diagram(slide, block: dict[str, Any], x: float, y: float, w: float, max_h: float) -> float:
        d = block["data"]
        dw, dh = float(d["width"]), float(d["height"])
        scale = min(w / dw, max_h / dh)
        draw_w, draw_h = dw * scale, dh * scale
        ox = x + (w - draw_w) / 2.0
        oy = y + (max_h - draw_h) / 2.0
        tx = lambda v: ox + float(v) * scale
        ty = lambda v: oy + float(v) * scale

        for e in d.get("elements", []):
            typ = e["type"]
            fill_rgb = hex_to_rgb(e.get("fill"), default=None)
            stroke_rgb = hex_to_rgb(e.get("stroke", "#526573"), default=muted)
            sw_pt = float(e.get("sw", 1.2)) * scale * 0.75
            dash = bool(e.get("dash", False))

            if typ == "rect":
                add_rect(
                    slide,
                    tx(e["x"]),
                    ty(e["y"]),
                    max(1.0, float(e["w"]) * scale),
                    max(1.0, float(e["h"]) * scale),
                    fill=fill_rgb,
                    border=stroke_rgb,
                    border_pt=sw_pt,
                    dash=dash,
                    rounded=bool(e.get("r", 0) >= 2),
                )
            elif typ == "ellipse":
                sh = slide.shapes.add_shape(
                    MSO_SHAPE.OVAL,
                    ex(tx(e["x"])),
                    ey(ty(e["y"])),
                    ex(max(2.0, float(e["w"]) * scale)),
                    ey(max(2.0, float(e["h"]) * scale)),
                )
                strip_shadow(sh)
                if fill_rgb is None:
                    sh.fill.background()
                else:
                    sh.fill.solid()
                    sh.fill.fore_color.rgb = fill_rgb
                style_line(sh, stroke_rgb, width_pt=sw_pt, dash=dash, arrow=False)
            elif typ in ("line", "polygon"):
                pts = e.get("points", [])
                if len(pts) < 2:
                    continue
                fb = slide.shapes.build_freeform(ex(tx(pts[0][0])), ey(ty(pts[0][1])))
                fb.add_line_segments([(ex(tx(p[0])), ey(ty(p[1]))) for p in pts[1:]], close=(typ == "polygon"))
                sh = fb.convert_to_shape()
                strip_shadow(sh)
                if typ == "polygon" and fill_rgb is not None:
                    sh.fill.solid()
                    sh.fill.fore_color.rgb = fill_rgb
                else:
                    sh.fill.background()
                style_line(sh, stroke_rgb, width_pt=sw_pt, dash=dash, arrow=bool(e.get("arrow", False)))
            elif typ == "text":
                raw = str(e.get("text", ""))
                if not raw.strip():
                    continue
                fs_px = float(e.get("fs", 16)) * scale
                size_pt = max(8.2, fs_px * 0.76)
                eff_px = max(fs_px, size_pt / 0.75)
                color_rgb = hex_to_rgb(e.get("color", "#1D1D1A"), default=ink) or ink
                bold = bool(e.get("bold", False))
                anchor = e.get("anchor", "start")
                lines = raw.split("\n")
                est_w = est_line_w(raw, eff_px) + 24.0
                box_h = max(eff_px * 1.4, (len(lines) - 1) * eff_px * 1.35 + eff_px * 1.35)
                ax = tx(e["x"])
                top_y = ty(e["y"]) - eff_px * 0.96
                if anchor == "middle":
                    bx, align = ax - est_w / 2.0, PP_ALIGN.CENTER
                elif anchor == "end":
                    bx, align = ax - est_w, PP_ALIGN.RIGHT
                else:
                    bx, align = ax, PP_ALIGN.LEFT
                add_textbox(
                    slide,
                    bx,
                    top_y,
                    est_w,
                    box_h,
                    raw,
                    size_pt=size_pt,
                    color=color_rgb,
                    bold=bold,
                    align=align,
                    valign=MSO_ANCHOR.TOP,
                    line_spacing=1.24,
                    word_wrap=False,
                )
        return draw_h

    def render_image(slide, block: dict[str, Any], x: float, y: float, w: float, max_h: float) -> float:
        im = Image.open(block["path"])
        iw, ih = im.size
        crop = block.get("crop")
        tmp_path = None
        pic_path = block["path"]
        if isinstance(crop, dict):
            left = int(round(iw * float(crop.get("left", 0))))
            top = int(round(ih * float(crop.get("top", 0))))
            right = int(round(iw * (1.0 - float(crop.get("right", 0)))))
            bottom = int(round(ih * (1.0 - float(crop.get("bottom", 0)))))
            cropped = im.crop((left, top, right, bottom))
            iw, ih = cropped.size
            tmp_f = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
            cropped.save(tmp_f.name)
            tmp_path = tmp_f.name
            pic_path = tmp_path
        ratio = iw / max(1, ih)
        draw_w = w
        draw_h = draw_w / ratio
        if draw_h > max_h:
            draw_h = max_h
            draw_w = draw_h * ratio
        lx = x + (w - draw_w) / 2.0
        ty_pos = y + max(0.0, (max_h - draw_h) / 2.0)
        slide.shapes.add_picture(pic_path, ex(lx), ey(ty_pos), width=ex(draw_w), height=ey(draw_h))
        if tmp_path:
            Path(tmp_path).unlink(missing_ok=True)
        return draw_h

    def render_chart(slide, block: dict[str, Any], x: float, y: float, w: float, max_h: float) -> float:
        """原生绘制简明折线/柱状图（与 huawei-html-ppt chart_svg 语义同源）。"""
        d = block["data"]
        labels = d["x"]
        series = d["series"]
        kind = d["kind"]
        maximum = max((float(v) for s in series for v in s["values"]), default=1.0) or 1.0
        maximum *= 1.12
        colors = [brand_red, muted, ink]
        bar_fills = [brand_red, RGBColor(0xBD, 0xBD, 0xBD), RGBColor(0xE7, 0xE7, 0xE7)]

        left_m, top_m, right_m, bot_m = 56.0, 34.0, 18.0, 54.0
        cw = max(80.0, w - left_m - right_m)
        ch = max(80.0, max_h - top_m - bot_m)
        ox, oy = x + left_m, y + top_m

        for i in range(5):
            gy = oy + ch - ch * i / 4.0
            val = maximum * i / 4.0
            fb = slide.shapes.build_freeform(ex(ox), ey(gy))
            fb.add_line_segments([(ex(ox + cw), ey(gy))], close=False)
            ln = fb.convert_to_shape()
            strip_shadow(ln)
            ln.fill.background()
            style_line(ln, RGBColor(0xD9, 0xD9, 0xD9), width_pt=0.6)
            add_textbox(slide, x, gy - 9, left_m - 6, 18, f"{val:.3g}", size_pt=9.5, color=muted, align=PP_ALIGN.RIGHT, valign=MSO_ANCHOR.MIDDLE)

        numeric_x = kind == "line" and len(labels) > 1 and all(isinstance(v, (int, float)) for v in labels)

        def px_fn(idx_x: int) -> float:
            if numeric_x:
                span = float(max(labels) - min(labels)) or 1.0
                return ox + cw * (float(labels[idx_x]) - float(min(labels))) / span
            return ox + cw * (idx_x + 0.5) / max(1, len(labels))

        tick_w = min(168.0, max(76.0, cw / max(1, len(labels)) * 0.92))
        for i, lbl in enumerate(labels):
            lx = px_fn(i)
            add_textbox(slide, lx - tick_w / 2.0, oy + ch + 4, tick_w, 22, str(lbl), size_pt=9.5, color=ink, align=PP_ALIGN.CENTER)

        y_lbl_txt = str(d.get("y_label", ""))
        y_lbl_w = est_line_w(y_lbl_txt, 12.6) + 12.0 if y_lbl_txt else 0.0
        leg_start_x = max(ox, x + 2.0 + y_lbl_w + 10.0)
        leg_avail_w = max(80.0, x + w - right_m - leg_start_x)

        for j, s_item in enumerate(series):
            col = colors[j % len(colors)]
            pts = []
            for i, val in enumerate(s_item["values"]):
                px_v = px_fn(i)
                py_v = oy + ch - float(val) / maximum * ch
                pts.append((px_v, py_v))
                if kind == "bar":
                    bw = cw / max(1, len(labels)) * 0.72 / max(1, len(series))
                    bx = px_v + bw * (j - len(series) / 2.0)
                    bh = max(1.0, oy + ch - py_v)
                    add_rect(slide, bx, py_v, max(2.0, bw - 3.0), bh, fill=bar_fills[j % len(bar_fills)], border=col, border_pt=0.75)
                else:
                    ov = slide.shapes.add_shape(MSO_SHAPE.OVAL, ex(px_v - 3.2), ey(py_v - 3.2), ex(6.4), ey(6.4))
                    strip_shadow(ov)
                    ov.fill.solid()
                    ov.fill.fore_color.rgb = col
                    style_line(ov, None)
            if kind == "line" and len(pts) >= 2:
                fb = slide.shapes.build_freeform(ex(pts[0][0]), ey(pts[0][1]))
                fb.add_line_segments([(ex(p[0]), ey(p[1])) for p in pts[1:]], close=False)
                pl = fb.convert_to_shape()
                strip_shadow(pl)
                pl.fill.background()
                style_line(pl, col, width_pt=1.8, dash=(j == 2))
            step_w = min(160.0, leg_avail_w / max(1, len(series)))
            leg_x = leg_start_x + j * step_w
            add_rect(slide, leg_x, y + 10, 14, 4, fill=col)
            add_textbox(slide, leg_x + 18, y + 2, max(60.0, step_w - 20.0), 18, str(s_item["name"]), size_pt=9.5, color=ink, valign=MSO_ANCHOR.MIDDLE)

        if d.get("x_label"):
            add_textbox(slide, ox, oy + ch + 30, cw, 18, str(d["x_label"]), size_pt=9.5, color=muted)
        if y_lbl_txt:
            add_textbox(slide, x + 2, y + 2, max(left_m, y_lbl_w), 18, y_lbl_txt, size_pt=9.5, color=muted)
        return max_h

    def render_table(slide, block: dict[str, Any], x: float, y: float, w: float, max_h: float, hl_tokens: set[str], compact: bool) -> float:
        headers = block["headers"]
        rows = block["rows"]
        n_rows = 1 + len(rows)
        n_cols = len(headers)
        widths = block.get("widths", [1.0 / n_cols] * n_cols)
        col_ws = [w * float(frac) for frac in widths]
        font_pt = 10.4 if (compact and n_rows >= 6) else (11.0 if compact else 11.8)
        pad_v = 3.0 if n_rows >= 6 else 3.8

        def calc_hs(f_pt: float, pv: float) -> list[float]:
            lh = f_pt * 1.333 * 1.18
            out = []
            for r_vals in [headers] + rows:
                ml = max(est_lines(val, max(24.0, col_ws[ci] - 10.0), f_pt) for ci, val in enumerate(r_vals))
                out.append(max(22.0, ml * lh + pv * 2.0 + 4.0))
            return out

        row_hs = calc_hs(font_pt, pad_v)
        while sum(row_hs) > max_h and font_pt > 8.6:
            font_pt -= 0.3
            pad_v = max(2.0, pad_v - 0.2)
            row_hs = calc_hs(font_pt, pad_v)
        tot_h = sum(row_hs)
        if tot_h > max_h:
            sc = max_h / tot_h
            row_hs = [h * sc for h in row_hs]
            tot_h = max_h

        tbl_shape = slide.shapes.add_table(n_rows, n_cols, ex(x), ey(y), ex(w), ey(tot_h))
        tbl = tbl_shape.table
        tbl.first_row = True
        for ci, cw in enumerate(col_ws):
            tbl.columns[ci].width = ex(cw)
        for ri, rh in enumerate(row_hs):
            tbl.rows[ri].height = ey(rh)
        for ci, h_txt in enumerate(headers):
            fill_cell(tbl.cell(0, ci), h_txt, size_pt=font_pt, color=ink, bold=True, bg=panel_bg, pad=(4.8, pad_v, 4.8, pad_v))
        for ri, r_vals in enumerate(rows, 1):
            for ci, val in enumerate(r_vals):
                norm = re.sub(r"\s+", "", str(val))
                is_red = norm in hl_tokens
                fill_cell(
                    tbl.cell(ri, ci),
                    str(val),
                    size_pt=font_pt,
                    color=brand_red if is_red else ink,
                    bold=is_red or (ci == 0),
                    bg=white,
                    pad=(4.8, pad_v, 4.8, pad_v),
                )
        return tot_h

    slides_spec = deck.get("slides", [])
    total_pages = len(slides_spec) + 1
    hl_map = _build_slide_highlight_map(deck)
    sub_hints = _parse_agenda_summaries(deck)
    chapter_lbl = str(deck.get("chapter", "AI 工作汇报"))

    prs = Presentation()
    prs.slide_width = slide_w_emu
    prs.slide_height = slide_h_emu
    blank = prs.slide_layouts[6]

    for page_num, s in enumerate(slides_spec, 1):
        sl = prs.slides.add_slide(blank)
        role = s.get("role")
        if role == "cover":
            add_textbox(sl, 80, 200, 1100, 120, s["title"], size_pt=36, color=ink, bold=True)
            add_notes(sl, s.get("notes"))
            continue

        if role == "agenda":
            add_textbox(sl, 820, 8, 420, 18, chapter_lbl, size_pt=8.5, color=muted, align=PP_ALIGN.RIGHT)
            add_textbox(sl, 74, 68, 600, 56, s.get("title", "目录"), size_pt=31.5, color=RGBColor(0x22, 0x22, 0x22), bold=True)
            add_rect(sl, 74, 138, 80, 4, fill=brand_red)
            chapters = s.get("chapters", [])
            active = s.get("active_chapter")
            n_ch = max(1, len(chapters))
            row_h = min(132.0, 460.0 / n_ch)
            y = 192.0 if n_ch >= 4 else 224.0
            for i, ch in enumerate(chapters, 1):
                p_txt = f"P{ch['start_page']}" if ch["start_page"] == ch["end_page"] else f"P{ch['start_page']}–{ch['end_page']}"
                if active and i < active:
                    nc, tc, pc, sc, b = completed_gray, completed_gray, completed_gray, completed_gray, False
                elif active == i:
                    nc, tc, pc, sc, b = brand_red, brand_red, brand_red, body_gray, True
                else:
                    nc, tc, pc, sc, b = (brand_red if not active else dark_gray), dark_gray, page_num_gray, muted, False
                add_textbox(sl, 74, y, 74, 46, f"{i:02d}", size_pt=24.0, color=nc, bold=True, valign=MSO_ANCHOR.MIDDLE)
                add_textbox(sl, 162, y, 896, 46, ch["title"], size_pt=22.0, color=tc, bold=b, valign=MSO_ANCHOR.MIDDLE)
                add_textbox(sl, 1066, y, 126, 46, p_txt, size_pt=16.0, color=pc, bold=b, align=PP_ALIGN.RIGHT, valign=MSO_ANCHOR.MIDDLE)
                if i in sub_hints:
                    add_textbox(sl, 162, y + 48, 1024, 42, sub_hints[i], size_pt=12.2, color=sc, line_spacing=1.32)
                if i < len(chapters):
                    add_rect(sl, 162, y + row_h - 14, 1030, 0.8, fill=RGBColor(0xE2, 0xE7, 0xEC))
                y += row_h
            add_footer(sl, page_num, total_pages)
            add_notes(sl, s.get("notes"))
            continue

        # 正文页
        add_textbox(sl, 820, 8, 420, 18, chapter_lbl, size_pt=8.5, color=muted, align=PP_ALIGN.RIGHT)
        title_txt = str(s["title"])
        title_pt = 22.5 if len(title_txt) <= 28 else (20.5 if len(title_txt) <= 36 else 18.5)
        add_textbox(sl, 40, 22, 1190, 44, title_txt, size_pt=title_pt, color=brand_red, bold=True, valign=MSO_ANCHOR.MIDDLE)
        add_rect(sl, 40, 72, 1200, 2.2, fill=brand_red)

        # 红底白字正方形“分析 / 结论”标签 + 浅灰通栏结论块
        conc_raw = s.get("conclusion", "")
        conc_txt = "\n".join(conc_raw) if isinstance(conc_raw, list) else str(conc_raw)
        conc_lines = est_lines(conc_txt, 1106.0, 13.5)
        conc_h = 68.0 if conc_lines <= 2 else min(94.0, 26.0 + conc_lines * 21.0)
        conc_y = 86.0
        add_rect(sl, 40, conc_y, conc_h, conc_h, fill=brand_red)
        add_textbox(
            sl,
            40,
            conc_y,
            conc_h,
            conc_h,
            "分析\n结论",
            size_pt=14.5 if conc_h <= 72 else 15.5,
            color=white,
            bold=True,
            align=PP_ALIGN.CENTER,
            valign=MSO_ANCHOR.MIDDLE,
            line_spacing=1.15,
        )
        add_rect(sl, 40 + conc_h, conc_y, 1200 - conc_h, conc_h, fill=panel_bg)
        add_textbox(
            sl,
            40 + conc_h + 14,
            conc_y + 4,
            1200 - conc_h - 24,
            conc_h - 8,
            conc_txt,
            size_pt=13.4 if conc_lines <= 2 else 12.6,
            color=ink,
            bold=False,
            valign=MSO_ANCHOR.MIDDLE,
            line_spacing=1.34,
        )

        # 内容面板网格
        panels = s.get("panels", [])
        body_y = conc_y + conc_h + 22.0
        body_h = 670.0 - body_y
        gap = 20.0
        layout = s.get("layout", "")
        widths = s.get("panel_widths")
        if not widths:
            if len(panels) == 1:
                widths = [1.0]
            elif layout in ("insight-system", "project-solution") and len(panels) == 2:
                widths = [2.45, 1.0]
            else:
                widths = [1.0] * len(panels)
        tot_w_frac = sum(float(v) for v in widths)
        avail_w = 1200.0 - gap * (len(panels) - 1)
        panel_ws = [avail_w * float(v) / tot_w_frac for v in widths]

        px_cur = 40.0
        hl_tokens = hl_map.get(page_num, set())
        for p_idx, (panel, pw) in enumerate(zip(panels, panel_ws)):
            add_rect(sl, px_cur, body_y, pw, body_h, fill=white, border=line_gray, border_pt=0.85)
            p_title = str(panel.get("title", ""))
            if p_title:
                tw_est = min(pw - 32.0, est_line_w(p_title, 19.5) + 22.0)
                add_rect(sl, px_cur + 14, body_y - 13, tw_est, 26, fill=white)
                add_textbox(sl, px_cur + 18, body_y - 13, tw_est, 26, p_title, size_pt=14.8, color=ink, bold=True, valign=MSO_ANCHOR.MIDDLE)

            inner_x = px_cur + 14.0
            inner_w = pw - 28.0
            cur_y = body_y + 20.0
            bottom_limit = body_y + body_h - 10.0
            compact = "compact-table" in str(panel.get("class", ""))
            blocks = panel.get("blocks", [])

            # 预估非图形块所需高度，以便给单幅主图分配最大可用纵深
            non_vis_est = 0.0
            vis_count = 0
            for blk in blocks:
                bk = blk.get("type")
                if bk in ("diagram", "image", "chart"):
                    vis_count += 1
                elif bk == "heading":
                    non_vis_est += 26.0
                elif bk == "text":
                    fs = 11.2 if blk.get("class") == "note" else (13.2 if blk.get("class") == "finding" else 12.2)
                    non_vis_est += est_lines(blk.get("text", ""), inner_w - 14, fs) * fs * 1.333 * 1.36 + 12.0
                elif bk == "bullets":
                    items = blk.get("items", [])
                    non_vis_est += sum(est_lines(f"• {it}", inner_w - 12, 11.8) * 21.0 + 5.0 for it in items) + 8.0
                elif bk == "table":
                    non_vis_est += (1 + len(blk.get("rows", []))) * 30.0 + 12.0

            for b_idx, blk in enumerate(blocks):
                rem_h = max(36.0, bottom_limit - cur_y)
                bk = blk.get("type")
                if bk == "diagram":
                    alloc = max(120.0, rem_h - max(0.0, non_vis_est)) if vis_count == 1 else rem_h / max(1, vis_count)
                    used = render_diagram(sl, blk, inner_x, cur_y, inner_w, min(rem_h, alloc))
                    cur_y += used + 8.0
                elif bk == "image":
                    alloc = max(120.0, rem_h - max(0.0, non_vis_est)) if vis_count == 1 else rem_h / max(1, vis_count)
                    used = render_image(sl, blk, inner_x, cur_y, inner_w, min(rem_h, alloc))
                    cur_y += used + 8.0
                elif bk == "chart":
                    alloc = max(140.0, rem_h - max(0.0, non_vis_est)) if vis_count == 1 else rem_h / max(1, vis_count)
                    used = render_chart(sl, blk, inner_x, cur_y, inner_w, min(rem_h, alloc))
                    cur_y += used + 8.0
                elif bk == "table":
                    after_reserve = 0.0
                    for rest in blocks[b_idx + 1 :]:
                        if rest.get("type") in ("text", "bullets", "heading"):
                            after_reserve += 44.0
                    used = render_table(sl, blk, inner_x, cur_y, inner_w, max(80.0, rem_h - after_reserve), hl_tokens, compact)
                    cur_y += used + 12.0
                elif bk == "heading":
                    add_textbox(sl, inner_x, cur_y, inner_w, 24, blk["text"], size_pt=12.6, color=brand_red, bold=True)
                    cur_y += 26.0
                elif bk == "text":
                    cls = str(blk.get("class", ""))
                    if cls == "finding":
                        fs = 12.4 if compact else 13.0
                        lines_n = est_lines(blk["text"], inner_w - 14, fs)
                        bh = max(28.0, lines_n * fs * 1.333 * 1.35 + 6.0)
                        add_rect(sl, inner_x, cur_y + 2, 3.2, bh - 4, fill=brand_red)
                        add_textbox(sl, inner_x + 10, cur_y, inner_w - 12, bh, blk["text"], size_pt=fs, color=ink, bold=True, line_spacing=1.32)
                        cur_y += bh + 8.0
                    elif cls == "note":
                        fs = 10.6 if compact else 11.2
                        lines_n = est_lines(blk["text"], inner_w, fs)
                        bh = max(22.0, lines_n * fs * 1.333 * 1.32 + 4.0)
                        add_textbox(sl, inner_x, cur_y, inner_w, bh, blk["text"], size_pt=fs, color=muted, line_spacing=1.28)
                        cur_y += bh + 6.0
                    else:
                        fs = 11.6 if compact else 12.4
                        lines_n = est_lines(blk["text"], inner_w, fs)
                        bh = max(24.0, lines_n * fs * 1.333 * 1.35 + 4.0)
                        add_textbox(sl, inner_x, cur_y, inner_w, bh, blk["text"], size_pt=fs, color=ink, line_spacing=1.32)
                        cur_y += bh + 6.0
                elif bk == "bullets":
                    fs = 11.4 if compact else 12.2
                    items = [f"• {it}" for it in blk.get("items", [])]
                    joined = "\n".join(items)
                    lines_n = sum(est_lines(it, inner_w - 4, fs) for it in items)
                    bh = min(rem_h, max(28.0, lines_n * fs * 1.333 * 1.36 + len(items) * 5.0))
                    tb = sl.shapes.add_textbox(ex(inner_x), ey(cur_y), ex(inner_w), ey(bh))
                    tf = tb.text_frame
                    tf.clear()
                    tf.word_wrap = True
                    for idx_it, it_txt in enumerate(items):
                        p = tf.paragraphs[0] if idx_it == 0 else tf.add_paragraph()
                        set_line_spacing(p, ratio=1.28, space_after_pt=4.0)
                        r = p.add_run()
                        r.text = it_txt
                        set_run_font(r, fs, color=ink)
                    cur_y += bh + 6.0
            px_cur += pw + gap

        add_footer(sl, page_num, total_pages)
        add_notes(sl, s.get("notes"))

    body_tmp = output_pptx.parent / f".body_{output_pptx.stem}.pptx"
    prs.save(str(body_tmp))
    if output_pptx.exists():
        output_pptx.unlink()

    cover_title = (
        str(slides_spec[0].get("title"))
        if slides_spec and slides_spec[0].get("role") == "cover" and slides_spec[0].get("title")
        else str(deck["title"])
    )

    cmd = [
        sys.executable,
        str(huawei_dir / "scripts" / "pptx_template_bookends.py"),
        "--input",
        str(body_tmp),
        "--template",
        str(tpl_path),
        "--output",
        str(output_pptx),
        "--title",
        cover_title,
        "--author",
        author,
        "--date",
        date_str,
    ]
    if department:
        cmd.extend(["--department", department])
    res = subprocess.run(cmd, capture_output=True, text=True)
    body_tmp.unlink(missing_ok=True)
    if res.returncode != 0:
        raise RuntimeError(f"合成华为模板封面/Thanks 失败：{res.stderr or res.stdout}")
    _sanitize_pptx_core(output_pptx, cover_title, author)
    return total_pages


def _sanitize_pptx_core(pptx_path: Path, title: str, author: str) -> None:
    """清理 PPTX 文档属性，写入准确标题与汇报作者。"""
    ns_cp = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
    ns_dc = "http://purl.org/dc/elements/1.1/"
    ET.register_namespace("cp", ns_cp)
    ET.register_namespace("dc", ns_dc)
    with zipfile.ZipFile(pptx_path, "r") as zin:
        items = {name: zin.read(name) for name in zin.namelist()}
    if "docProps/core.xml" not in items:
        return
    root = ET.fromstring(items["docProps/core.xml"])
    for tag, value in ((f"{{{ns_dc}}}title", title), (f"{{{ns_dc}}}creator", author)):
        el = root.find(tag)
        if el is None:
            el = ET.SubElement(root, tag)
        el.text = value
    items["docProps/core.xml"] = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    tmp_out = pptx_path.with_suffix(".sanitized.pptx")
    with zipfile.ZipFile(tmp_out, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for name, raw in items.items():
            zout.writestr(name, raw)
    os.replace(tmp_out, pptx_path)


def _read_default_author(huawei_dir: Path) -> str:
    cfg = huawei_dir / "assets" / "templates" / "default.json"
    if cfg.is_file():
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
            if data.get("author"):
                return str(data["author"])
        except Exception:
            pass
    return "AI 工作汇报"


def _pptx_deps_available() -> bool:
    try:
        import PIL  # noqa: F401
        import pptx  # noqa: F401

        return True
    except ImportError:
        return False


def cmd_validate(args: argparse.Namespace) -> int:
    req_path = Path(args.request).expanduser().resolve()
    if not req_path.is_file():
        print(json.dumps({"ok": False, "errors": [f"未找到请求文件：{req_path}"], "warnings": []}, ensure_ascii=False, indent=2))
        return 2
    huawei_dir = locate_huawei_ppt_dir(args.huawei_ppt_dir)
    request = json.loads(req_path.read_text(encoding="utf-8-sig"))
    report = validate_work_report(request, huawei_dir)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


def cmd_render(args: argparse.Namespace) -> int:
    req_path = Path(args.request).expanduser().resolve()
    if not req_path.is_file():
        print(f"错误：未找到请求文件：{req_path}", file=sys.stderr)
        return 2
    out_dir = Path(args.output_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    huawei_dir = locate_huawei_ppt_dir(args.huawei_ppt_dir)
    request = json.loads(req_path.read_text(encoding="utf-8-sig"))

    # 第 1 步：强制先过门禁校验
    val = validate_work_report(request, huawei_dir)
    (out_dir / "work-report-validation.json").write_text(json.dumps(val, ensure_ascii=False, indent=2), encoding="utf-8")
    if not val["ok"]:
        print(json.dumps(val, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    # 第 2 步：调用 huawei-html-ppt 同源渲染离线 HTML + .svg + .drawio
    huawei_ppt = _load_huawei_ppt_module(huawei_dir)
    hw_out = huawei_ppt.render(request, out_dir)
    html_path = Path(hw_out["html"]).resolve()
    deck = json.loads(Path(hw_out["deck"]).read_text(encoding="utf-8"))

    meta = deck.get("work_report_meta") or request.get("work_report_meta") or {}
    author = args.author or str(meta.get("author") or _read_default_author(huawei_dir))
    date_str = args.date or str(meta.get("date") or (request.get("frontmatter") or {}).get("date") or "")
    if not date_str:
        from datetime import date as _date

        date_str = _date.today().isoformat()

    result: dict[str, Any] = {
        "ok": True,
        "html": str(html_path),
        "deck_model": hw_out["deck"],
        "diagrams_dir": str(out_dir / "diagrams"),
        "validation_warnings": val["warnings"],
        "pptx": None,
        "png_dir": None,
        "png_count": 0,
        "table_cells_verified": 0,
    }

    want_pptx = args.pptx == "on" or (args.pptx == "auto" and _pptx_deps_available())
    if args.pptx == "on" and not _pptx_deps_available():
        print("错误：--pptx on 需要当前 Python 环境安装 python-pptx 与 Pillow。", file=sys.stderr)
        return 2

    if want_pptx:
        pptx_path = out_dir / f"{deck['title']}.pptx"
        tpl = Path(args.template).expanduser().resolve() if args.template else None
        total_pages = _build_native_pptx(
            deck,
            huawei_dir,
            pptx_path,
            author=author,
            date_str=date_str,
            department=args.department,
            template_path=tpl,
        )
        result["pptx"] = str(pptx_path)
        result["total_pages"] = total_pages

        png_dir = Path(args.png_dir).expanduser().resolve() if args.png_dir else (out_dir / ".preview_pngs")
        cover_png = thanks_png = None
        try:
            pngs = render_pptx_to_pngs(pptx_path, png_dir, dpi=args.dpi)
            cover_png, thanks_png = pngs[0], pngs[-1]
            result["png_dir"] = str(png_dir)
            result["png_count"] = len(pngs)
        except Exception as exc:
            result["png_warning"] = f"未能自动渲染 PNG 预览（仍保留原生 PPTX 与 HTML）：{exc}"

        _polish_html_document(html_path, deck, total_pages=total_pages, cover_png=cover_png, thanks_png=thanks_png)
        result["table_cells_verified"] = _verify_pptx_vs_html_tables(pptx_path, html_path)
    else:
        if args.pptx == "auto":
            result["pptx_skipped_reason"] = "当前 Python 缺少 python-pptx 或 Pillow，已优雅降级输出离线 HTML 与可编辑 SVG/draw.io"
        _polish_html_document(html_path, deck, total_pages=len(deck.get("slides", [])))
        result["total_pages"] = len(deck.get("slides", []))

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cmd_render_png(args: argparse.Namespace) -> int:
    pptx_path = Path(args.pptx).expanduser().resolve()
    if not pptx_path.is_file():
        print(f"错误：PPTX 文件不存在：{pptx_path}", file=sys.stderr)
        return 2
    out_dir = Path(args.output_dir).expanduser().resolve()
    try:
        pngs = render_pptx_to_pngs(pptx_path, out_dir, dpi=args.dpi)
    except Exception as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    print(json.dumps({"ok": True, "output_dir": str(out_dir), "count": len(pngs), "files": [p.name for p in pngs]}, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = ChineseArgumentParser(
        add_help=False,
        description="AI 复杂任务工作汇报 PPT 契约校验、华为风 HTML/PPTX 同源渲染与逐页视觉验收转图工具。",
    )
    parser._positionals.title = "子命令"
    parser._optionals.title = "全局选项"
    parser.add_argument("-h", "--help", action="help", help="显示帮助信息并退出")
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", add_help=False, help="校验 request.json 是否满足 STAR/DFX/时间线与华为格式契约")
    p_val.add_argument("-h", "--help", action="help", help="显示帮助信息并退出")
    p_val.add_argument("request", help="输入的 request.json 文件路径")
    p_val.add_argument("--huawei-ppt-dir", help="显式指定本机 huawei-html-ppt Skill 目录")
    p_val.set_defaults(func=cmd_validate)

    p_ren = sub.add_parser("render", add_help=False, help="校验并同源生成华为风格离线 HTML、SVG/draw.io 与原生 PPTX")
    p_ren.add_argument("-h", "--help", action="help", help="显示帮助信息并退出")
    p_ren.add_argument("request", help="输入的 request.json 文件路径")
    p_ren.add_argument("--output-dir", "-o", required=True, help="交付物输出目录（须位于用户工作区内）")
    p_ren.add_argument("--pptx", choices=("auto", "on", "off"), default="auto", help="是否同步生成原生 PPTX（默认 auto）")
    p_ren.add_argument("--render-png", action="store_true", help="导出 PPTX 后强制保留高清 PNG 预览图（auto/on 生成 PPTX 时已默认尝试）")
    p_ren.add_argument("--png-dir", help="自定义 PNG 预览输出目录（默认 <output-dir>/.preview_pngs）")
    p_ren.add_argument("--dpi", type=int, default=144, help="PNG 导出分辨率 DPI（默认 144）")
    p_ren.add_argument("--author", help="覆盖封面作者信息")
    p_ren.add_argument("--date", help="覆盖封面版本日期（YYYY-MM-DD）")
    p_ren.add_argument("--department", help="可选封面部门名称（不提供则不显示）")
    p_ren.add_argument("--template", help="可选覆盖华为浅色 16:9 模板 PPTX 路径")
    p_ren.add_argument("--huawei-ppt-dir", help="显式指定本机 huawei-html-ppt Skill 目录")
    p_ren.set_defaults(func=cmd_render)

    p_png = sub.add_parser("render-png", add_help=False, help="将任意 PPTX 逐页导出高清 PNG 供多模态视觉验收")
    p_png.add_argument("-h", "--help", action="help", help="显示帮助信息并退出")
    p_png.add_argument("pptx", help="待渲染的 PPTX 文件路径")
    p_png.add_argument("--output-dir", "-o", required=True, help="PNG 输出目录")
    p_png.add_argument("--dpi", type=int, default=144, help="渲染分辨率 DPI（默认 144）")
    p_png.set_defaults(func=cmd_render_png)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except Exception as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
