#!/usr/bin/env python3
"""paper-figure-draw 轻量公共模块（仅依赖 Python 标准库）。

提供视觉令牌加载、TeX pt ↔ PDF bp 统一换算、SHA-256 计算与安全原子写工具，
避免 figcheck.py / validate_data.py 产生不必要的 Matplotlib 重依赖。
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import tempfile
from typing import Any

SKILL_ROOT = pathlib.Path(__file__).resolve().parents[1]
ASSETS_DIR = SKILL_ROOT / "assets"
TOKENS_PATH = ASSETS_DIR / "tokens.json"
POOL_INDEX_PATH = ASSETS_DIR / "reference-pool" / "index.json"

PDF_BP_PER_INCH = 72.0
TEX_PT_PER_INCH = 72.27
TEX_PT_TO_BP = PDF_BP_PER_INCH / TEX_PT_PER_INCH
BP_TO_TEX_PT = TEX_PT_PER_INCH / PDF_BP_PER_INCH


def load_tokens(path: pathlib.Path | str | None = None) -> dict[str, Any]:
    """读取视觉令牌 JSON。"""
    target = pathlib.Path(path) if path else TOKENS_PATH
    if not target.is_file():
        raise FileNotFoundError(f"找不到视觉令牌文件：{target}")
    return json.loads(target.read_text(encoding="utf-8"))


def load_pool_index(path: pathlib.Path | str | None = None) -> dict[str, Any]:
    """读取参考图池索引 JSON。"""
    target = pathlib.Path(path) if path else POOL_INDEX_PATH
    if not target.is_file():
        raise FileNotFoundError(f"找不到参考图池索引：{target}")
    return json.loads(target.read_text(encoding="utf-8"))


def tex_pt_to_bp(tex_pt: float) -> float:
    """将 TeX pt 精确换算为 PDF bp（1 in = 72.27 TeX pt = 72 PDF bp）。"""
    return float(tex_pt) * TEX_PT_TO_BP


def bp_to_tex_pt(bp: float) -> float:
    """将 PDF bp 精确换算为 TeX pt。"""
    return float(bp) * BP_TO_TEX_PT


def sha256_file(path: pathlib.Path | str) -> str:
    """计算文件 SHA-256 十六进制摘要。"""
    h = hashlib.sha256()
    with pathlib.Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_replace_bytes(target: pathlib.Path | str, data: bytes) -> pathlib.Path:
    """先写入同目录临时文件再原子替换，避免半成品污染目标路径。"""
    dst = pathlib.Path(target).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dst.name}.", suffix=".tmp", dir=dst.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, dst)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return dst


def write_json_atomic(target: pathlib.Path | str, obj: Any) -> pathlib.Path:
    """以 UTF-8 格式化 JSON 原子落盘。"""
    payload = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return atomic_replace_bytes(target, payload)
