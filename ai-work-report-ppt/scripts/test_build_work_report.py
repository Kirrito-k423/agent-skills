#!/usr/bin/env python3
"""ai-work-report-ppt 契约校验与渲染流水线单元测试。"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import build_work_report as bwr  # noqa: E402


def make_sample_diagram(title: str) -> dict:
    return {
        "title": title,
        "width": 900,
        "height": 340,
        "elements": [
            {"type": "rect", "x": 40, "y": 90, "w": 200, "h": 90, "fill": "#EDF2F6", "stroke": "#999999", "r": 4},
            {"type": "text", "x": 140, "y": 140, "text": "阶段一：任务拆解", "fs": 18, "bold": True, "color": "#1D1D1A", "anchor": "middle"},
            {"type": "line", "points": [[240, 135], [340, 135]], "stroke": "#C00000", "sw": 1.6, "arrow": True},
            {"type": "rect", "x": 340, "y": 90, "w": 220, "h": 90, "fill": "#F8EDEC", "stroke": "#C00000", "r": 4},
            {"type": "text", "x": 450, "y": 140, "text": "阶段二：核心设计", "fs": 18, "bold": True, "color": "#C00000", "anchor": "middle"},
        ],
    }


def make_valid_request() -> dict:
    return {
        "text": "测试 AI 复杂任务工作汇报 PPT 渲染",
        "style": "insight-analysis",
        "purpose": "understand",
        "content_kind": "mechanism",
        "include_frontmatter": True,
        "frontmatter": {
            "title": "示例 AI 工作汇报",
            "subtitle": "单元测试端到端样例",
            "date": "2026-12-22",
            "repeat_agenda": True,
            "chapters": [
                {"title": "情境定位与任务拆解", "start_content": 1, "end_content": 1},
                {"title": "核心设计与决策验证", "start_content": 2, "end_content": 3},
                {"title": "DFX 与全景时间线", "start_content": 4, "end_content": 5},
            ],
        },
        "deck": {
            "title": "示例AI工作汇报",
            "style": "insight-analysis",
            "chapter": "AI 工作汇报单测",
            "agenda_summaries": {
                "1": "交代背景痛点与三阶段执行路径",
                "2": "拆解核心逻辑图与关键方案取舍",
                "3": "盘点质量属性落地并绘制全景时间线",
            },
            "table_highlights": {
                "3": ["方案 B（采用）"],
                "4": ["已落地"],
            },
            "work_report_meta": {
                "task_name": "测试任务",
                "audience": "技术主管与非该领域同事",
                "execution_decoupled": True,
                "reporter_role": "独立复盘汇报子代理",
                "author": "测试汇报人",
                "date": "2026-12-22",
                "star_coverage": {
                    "situation_slides": [1],
                    "task_slides": [1],
                    "action_design_slides": [2],
                    "action_decision_slides": [3],
                    "result_slides": [3],
                    "dfx_slides": [4],
                    "timeline_slides": [5],
                },
                "phases": [
                    {
                        "chapter_index": 1,
                        "chapter_title": "情境定位与任务拆解",
                        "stage_goal": "澄清原始痛点与阶段边界",
                        "difficulty": "需压缩细碎过程保留关键脉络",
                        "milestone": "确定三阶段结构",
                    },
                    {
                        "chapter_index": 2,
                        "chapter_title": "核心设计与决策验证",
                        "stage_goal": "完成主流程架构与验证闭环",
                        "difficulty": "双端输出一致性保障",
                        "milestone": "通过双端校验测试",
                    },
                    {
                        "chapter_index": 3,
                        "chapter_title": "DFX 与全景时间线",
                        "stage_goal": "盘点非功能质量并收官复盘",
                        "difficulty": "阶段与目录需严格对齐",
                        "milestone": "交付可验收全套 PPT",
                    },
                ],
                "dfx_dimensions": [
                    {"dimension": "全面性（Completeness）", "status": "已落地", "summary": "覆盖正常与缺依赖降级路径"},
                    {"dimension": "易用性（Usability）", "status": "已落地", "summary": "单命令完成校验与双端输出"},
                    {"dimension": "可扩展性（Extensibility）", "status": "已落地", "summary": "数据驱动高亮与导读，无硬编码"},
                ],
                "glossary": [
                    {"term": "STAR", "plain_zh": "按情境-任务-行动-结果四步结构化讲清一件事的方法"},
                    {"term": "DFX", "plain_zh": "主流程之外的全面性、易用性、可扩展性、可靠性等质量设计"},
                ],
                "evidence_sources": [
                    {"id": "E1", "type": "unit_test", "ref": "test_build_work_report.py 自动化验证", "verified": True},
                ],
            },
            "slides": [
                {
                    "title": "背景痛点与三阶段执行拆解",
                    "layout": "insight-evidence",
                    "conclusion": "将复杂任务拆为三阶段，兼顾小白可读与专家可验收。",
                    "panels": [
                        {
                            "title": "原始背景（Situation）",
                            "blocks": [
                                {"type": "text", "class": "finding", "text": "AI 只给几百字结果导致验收黑盒。"},
                                {"type": "text", "class": "note", "text": "术语注：STAR（情境-任务-行动-结果四步汇报法）。"},
                            ],
                        },
                        {
                            "title": "阶段目标（Task）",
                            "blocks": [
                                {
                                    "type": "table",
                                    "headers": ["阶段", "核心产出"],
                                    "rows": [["阶段 1", "范围与骨架"], ["阶段 2", "核心设计与校验"], ["阶段 3", "DFX 与时间线"]],
                                }
                            ],
                        },
                    ],
                },
                {
                    "title": "核心架构与数据流设计",
                    "layout": "insight-system",
                    "conclusion": "通过统一数据模型同时驱动离线 HTML 与原生 PPTX。",
                    "panels": [
                        {
                            "title": "核心流程逻辑图",
                            "class": "diagram-panel",
                            "blocks": [{"type": "diagram", "data": make_sample_diagram("核心逻辑图")}],
                        },
                        {
                            "title": "设计要点",
                            "blocks": [{"type": "bullets", "items": ["主执行与汇报解耦", "同源校验杜绝口径漂移"]}],
                        },
                    ],
                },
                {
                    "title": "关键困难决策与实证结果",
                    "layout": "insight-evidence",
                    "conclusion": "采用数据驱动高亮与模板复用方案 B，兼顾保真与可维护。",
                    "panels": [
                        {
                            "title": "方案决策对比",
                            "class": "compact-table",
                            "blocks": [
                                {
                                    "type": "table",
                                    "headers": ["方案", "结论"],
                                    "rows": [["方案 A（硬编码）", "淘汰"], ["方案 B（采用）", "通过单测验证"]],
                                }
                            ],
                        },
                        {
                            "title": "实证结果",
                            "blocks": [
                                {
                                    "type": "chart",
                                    "data": {
                                        "kind": "bar",
                                        "title": "校验覆盖项对比",
                                        "x_label": "对比方案说明",
                                        "y_label": "门禁项数量",
                                        "x": ["无门禁基线", "本 Skill 方案"],
                                        "series": [{"name": "自动门禁数", "values": [1, 8]}],
                                    },
                                }
                            ],
                        },
                    ],
                },
                {
                    "title": "DFX 工程完备性设计",
                    "layout": "insight-mechanism",
                    "conclusion": "主线之外同步落地全面性、易用性与可扩展性三类质量保障。",
                    "panels": [
                        {
                            "title": "DFX（主流程之外的质量属性设计）清单",
                            "class": "compact-table",
                            "blocks": [
                                {
                                    "type": "table",
                                    "headers": ["维度", "状态", "落地说明"],
                                    "rows": [
                                        ["全面性", "已落地", "支持缺依赖优雅降级"],
                                        ["易用性", "已落地", "单条命令校验与渲染"],
                                        ["可扩展性", "已落地", "数据驱动高亮与导读"],
                                    ],
                                }
                            ],
                        }
                    ],
                },
                {
                    "title": "全景工作时间线与里程碑",
                    "layout": "insight-mechanism",
                    "conclusion": "时间线严格对齐目录三阶段，标清困难转折与里程碑产出。",
                    "panels": [
                        {
                            "title": "阶段-困难-里程碑全景图",
                            "class": "diagram-panel",
                            "blocks": [{"type": "diagram", "data": make_sample_diagram("全景时间线")}],
                        }
                    ],
                },
            ],
        },
    }


class TestBuildWorkReport(unittest.TestCase):
    def setUp(self) -> None:
        self.huawei_dir = bwr.locate_huawei_ppt_dir()

    def test_valid_request_passes(self) -> None:
        req = make_valid_request()
        res = bwr.validate_work_report(req, self.huawei_dir)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["errors"], [])

    def test_missing_design_diagram_blocked(self) -> None:
        req = make_valid_request()
        req["deck"]["slides"][1]["panels"] = [{"title": "纯文字", "blocks": [{"type": "text", "text": "没有画图"}]}]
        res = bwr.validate_work_report(req, self.huawei_dir)
        self.assertFalse(res["ok"])
        self.assertTrue(any("缺少逻辑图" in e for e in res["errors"]), res["errors"])

    def test_phase_chapter_mismatch_blocked(self) -> None:
        req = make_valid_request()
        req["deck"]["work_report_meta"]["phases"][0]["chapter_title"] = "改坏的章节名"
        res = bwr.validate_work_report(req, self.huawei_dir)
        self.assertFalse(res["ok"])
        self.assertTrue(any("阶段标题不一致" in e for e in res["errors"]), res["errors"])

    def test_insufficient_dfx_blocked(self) -> None:
        req = make_valid_request()
        req["deck"]["work_report_meta"]["dfx_dimensions"] = req["deck"]["work_report_meta"]["dfx_dimensions"][:2]
        res = bwr.validate_work_report(req, self.huawei_dir)
        self.assertFalse(res["ok"])
        self.assertTrue(any("dfx_dimensions" in e for e in res["errors"]), res["errors"])

    def test_defensive_phrase_and_acronym_warned(self) -> None:
        req = make_valid_request()
        req["deck"]["slides"][0]["panels"][0]["blocks"].append(
            {"type": "text", "text": "本方案仅供参考，依赖未解释的 XYZQ 机制。"}
        )
        res = bwr.validate_work_report(req, self.huawei_dir)
        self.assertTrue(res["ok"])
        self.assertTrue(any("仅供参考" in w for w in res["warnings"]), res["warnings"])
        self.assertTrue(any("XYZQ" in w for w in res["warnings"]), res["warnings"])

    def test_end_to_end_render_cli(self) -> None:
        req = make_valid_request()
        with tempfile.TemporaryDirectory(prefix="test-ai-work-report-") as tmp:
            tmp_path = Path(tmp)
            req_file = tmp_path / "request.json"
            out_dir = tmp_path / "out"
            req_file.write_text(json.dumps(req, ensure_ascii=False, indent=2), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(SCRIPT_DIR / "build_work_report.py"), "render", str(req_file), "-o", str(out_dir), "--pptx", "auto"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["ok"])
            self.assertTrue(Path(payload["html"]).is_file())
            self.assertTrue(list((out_dir / "diagrams").glob("*.svg")))
            self.assertTrue(list((out_dir / "diagrams").glob("*.drawio")))
            if bwr._pptx_deps_available():
                self.assertIsNotNone(payload["pptx"])
                pptx_file = Path(payload["pptx"])
                self.assertTrue(pptx_file.is_file())
                self.assertGreater(payload["table_cells_verified"], 0)
                import zipfile
                with zipfile.ZipFile(pptx_file, "r") as zf:
                    slide1_xml = zf.read("ppt/slides/slide1.xml").decode("utf-8", errors="ignore")
                self.assertIn("示例 AI 工作汇报", slide1_xml)


if __name__ == "__main__":
    unittest.main()
