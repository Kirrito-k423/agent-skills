#!/usr/bin/env python3
"""从论文 PDF、SVG 或高分图片导出并裁切视频素材，严格拦截路径穿越与跨条目覆盖，记录脱敏清单与 SHA-256。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image


class ChineseArgumentParser(argparse.ArgumentParser):
    def format_usage(self) -> str:
        return super().format_usage().replace("usage: ", "用法：", 1)

    def format_help(self) -> str:
        return super().format_help().replace("usage: ", "用法：", 1)

    def error(self, message: str) -> None:
        replacements = (
            ("the following arguments are required:", "缺少必需参数："),
            ("unrecognized arguments:", "无法识别的参数："),
            ("ignored explicit argument ", "忽略了多余的显式参数值 "),
            ("expected at least one argument", "至少需要一个参数值"),
            ("expected one argument", "需要一个参数值"),
            ("expected 1 argument", "需要 1 个参数值"),
            ("not allowed with argument ", "不能同时使用参数 "),
            ("ambiguous option:", "存在歧义的选项："),
            ("could match", "可能匹配"),
            ("invalid choice:", "无效选项："),
            ("choose from", "可选范围："),
            ("invalid int value:", "无效整数："),
            ("invalid float value:", "无效小数："),
            ("argument ", "参数 "),
        )
        for src, dst in replacements:
            message = message.replace(src, dst)
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: 错误：{message}\n")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_rel_path(target: Path, project: Path) -> str:
    """将路径转为相对工程目录的脱敏路径，避免泄漏个人主目录名。"""
    try:
        rel = os.path.relpath(str(target), str(project))
        return rel.replace("\\", "/")
    except Exception:
        return target.name


def parse_args() -> argparse.Namespace:
    parser = ChineseArgumentParser(
        add_help=False,
        description="按素材清单批量渲染 PDF/SVG 并按需高清裁切，写入 public/figures/asset-manifest.json。",
    )
    parser._positionals.title = "位置参数"
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示此帮助信息并退出")
    parser.add_argument("--project", required=True, type=Path, help="视频工程根目录")
    parser.add_argument("--manifest", required=True, type=Path, help="素材清单 JSON 文件路径")
    parser.add_argument("--dpi", type=int, default=300, help="PDF 默认渲染 DPI（默认 300）")
    parser.add_argument("--max-texture", type=int, default=4096, help="单边最大像素上限（默认 4096）")
    return parser.parse_args()


def render_pdf_page(source: Path, page: int, dpi: int, tmp_dir: Path) -> Path:
    pdftoppm = shutil.which("pdftoppm")
    if not pdftoppm:
        raise RuntimeError("未找到 pdftoppm，无法将 PDF 转为高清 PNG。")
    prefix = tmp_dir / "page"
    cmd = [pdftoppm, "-png", "-r", str(dpi), "-f", str(page), "-l", str(page), "-singlefile", str(source), str(prefix)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"pdftoppm 转换失败（{source.name}）：{proc.stderr.strip()}")
    out_png = prefix.with_suffix(".png")
    if not out_png.is_file():
        raise RuntimeError(f"未生成预期 PNG 文件：{out_png.name}")
    return out_png


def render_svg(source: Path, width: int, tmp_dir: Path) -> Path:
    rsvg = shutil.which("rsvg-convert")
    if not rsvg:
        raise RuntimeError("未找到 rsvg-convert，无法将 SVG 转为 PNG。")
    out_png = tmp_dir / "svg.png"
    cmd = [rsvg, "-w", str(width), "-o", str(out_png), str(source)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"rsvg-convert 转换失败（{source.name}）：{proc.stderr.strip()}")
    return out_png


def resolve_safe_output(figures_dir: Path, raw_name: str, asset_id: str) -> Path:
    """严防路径穿越与符号链接覆写：目标路径自身不得为符号链接，且必须严格位于 figures_dir 目录内。"""
    if not raw_name or Path(raw_name).is_absolute():
        raise ValueError(f"素材输出路径不得为绝对路径或空值（{asset_id}）：{raw_name!r}")
    raw_out = figures_dir / raw_name
    if raw_out.is_symlink():
        raise ValueError(f"素材输出路径为符号链接，拒绝覆写（{asset_id}）：{raw_name!r}")
    out_path = raw_out.resolve()
    try:
        out_path.relative_to(figures_dir.resolve())
    except ValueError as exc:
        raise ValueError(f"素材输出路径越出 public/figures/ 目录（{asset_id}）：{raw_name!r}") from exc
    if out_path == figures_dir.resolve():
        raise ValueError(f"素材输出路径不能指向目录本身（{asset_id}）")
    return out_path


def path_identity_keys(path: Path) -> set[tuple[str, object]]:
    """生成路径身份键：同时包含大小写无关规范路径与已存在文件的 (st_dev, st_ino)，拦截 APFS/NTFS 大小写别名与硬链接覆写。"""
    resolved = path.resolve()
    keys: set[tuple[str, object]] = {
        ("normcase", os.path.normcase(str(resolved))),
        ("lower", str(resolved).lower()),
    }
    try:
        st = resolved.stat()
        keys.add(("inode", (st.st_dev, st.st_ino)))
    except OSError:
        pass
    return keys


def preflight_assets(
    assets: list[dict],
    project: Path,
    figures_dir: Path,
    manifest_in: Path,
    manifest_out: Path,
) -> list[tuple[dict, str, Path, Path, str]]:
    """写入任何文件前先完成全清单预检：统一校验所有源图、输出图、输入清单与固定输出清单的路径身份，拦截原地/跨条目/大小写/硬链接覆写。"""
    planned: list[tuple[dict, str, Path, Path, str]] = []
    seen_ids: set[str] = set()
    seen_output_keys: set[tuple[str, object]] = set()
    all_source_keys: dict[tuple[str, object], Path] = {}
    all_output_keys: dict[tuple[str, object], Path] = {}

    # 预先登记固定输出清单 asset-manifest.json，防止与任何源图、输出图或输入清单共享路径/硬链接
    manifest_in_keys = path_identity_keys(manifest_in)
    manifest_out_keys = path_identity_keys(manifest_out)
    if manifest_out_keys & manifest_in_keys:
        raise ValueError(
            f"输入清单与固定输出清单指向同一文件，拒绝覆盖输入清单：{safe_rel_path(manifest_in, project)}"
        )
    seen_output_keys.update(manifest_out_keys)
    for k in manifest_out_keys:
        all_output_keys.setdefault(k, manifest_out)
    for k in manifest_in_keys:
        all_source_keys.setdefault(k, manifest_in)

    for idx, item in enumerate(assets):
        if not isinstance(item, dict):
            raise ValueError(f"第 {idx} 项素材条目必须为 JSON 对象")
        asset_id = str(item.get("id", "")).strip()
        if not asset_id or any(ch in asset_id for ch in ("/", "\\", "..")):
            raise ValueError(f"素材 id 非法：{asset_id!r}")
        if asset_id in seen_ids:
            raise ValueError(f"检测到重复素材 id：{asset_id}")
        seen_ids.add(asset_id)

        if "source" not in item or not str(item["source"]).strip():
            raise ValueError(f"素材缺少 source 路径（{asset_id}）")
        raw_source = Path(item["source"]).expanduser()
        source = raw_source.resolve() if raw_source.is_absolute() else (project / raw_source).resolve()
        if not source.is_file():
            raise FileNotFoundError(f"素材源文件不存在（{asset_id}）：{safe_rel_path(source, project)}")

        asset_type = item.get("type")
        if not asset_type:
            ext = source.suffix.lower()
            asset_type = "pdf" if ext == ".pdf" else "svg" if ext == ".svg" else "image"

        out_name = item.get("output") or f"{asset_id}.png"
        out_path = resolve_safe_output(figures_dir, out_name, asset_id)

        src_keys = path_identity_keys(source)
        out_keys = path_identity_keys(out_path)
        if out_keys & seen_output_keys:
            raise ValueError(f"检测到重复素材输出路径（含清单文件、大小写或硬链接别名，{asset_id}）：{out_name}")
        if src_keys & out_keys:
            raise ValueError(f"输入与输出指向同一文件，拒绝原地覆盖（{asset_id}）：{out_name}")

        seen_output_keys.update(out_keys)
        for k in src_keys:
            all_source_keys.setdefault(k, source)
        for k in out_keys:
            all_output_keys.setdefault(k, out_path)
        planned.append((item, asset_id, source, out_path, asset_type))

    cross_conflicts = set(all_source_keys.keys()) & set(all_output_keys.keys())
    if cross_conflicts:
        sample = sorted({safe_rel_path(all_source_keys[k], project) for k in cross_conflicts})
        raise ValueError(f"检测到跨条目或清单输入输出路径冲突（含大小写别名或硬链接），拒绝覆写源文件：{sample}")

    return planned


def process_planned_asset(
    item: dict,
    asset_id: str,
    source: Path,
    out_path: Path,
    asset_type: str,
    default_dpi: int,
    max_texture: int,
    project: Path,
    figures_dir: Path,
) -> dict:
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="w2v_asset_") as td:
        tmp_dir = Path(td)
        if asset_type == "pdf":
            page = int(item.get("page", 1))
            dpi = int(item.get("dpi", default_dpi))
            raw_png = render_pdf_page(source, page, dpi, tmp_dir)
        elif asset_type == "svg":
            svg_w = int(item.get("width", 2400))
            raw_png = render_svg(source, svg_w, tmp_dir)
        else:
            raw_png = source

        with Image.open(raw_png) as img:
            img = img.convert("RGBA") if img.mode in ("RGBA", "LA", "P") else img.convert("RGB")
            full_w, full_h = img.size

            crop_box = None
            if "cropNorm" in item:
                x0, y0, x1, y1 = item["cropNorm"]
                crop_box = (
                    max(0, int(round(x0 * full_w))),
                    max(0, int(round(y0 * full_h))),
                    min(full_w, int(round(x1 * full_w))),
                    min(full_h, int(round(y1 * full_h))),
                )
            elif "cropPx" in item:
                x, y, w, h = item["cropPx"]
                crop_box = (max(0, int(x)), max(0, int(y)), min(full_w, int(x + w)), min(full_h, int(y + h)))

            if crop_box is not None:
                if crop_box[2] <= crop_box[0] or crop_box[3] <= crop_box[1]:
                    raise ValueError(f"裁切区域无效（{asset_id}）：{crop_box}")
                img = img.crop(crop_box)

            w, h = img.size
            longest = max(w, h)
            if longest > max_texture:
                scale = max_texture / float(longest)
                img = img.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.Resampling.LANCZOS)

            img.save(out_path, format="PNG", optimize=True)
            final_w, final_h = img.size

    rel_out = out_path.relative_to(figures_dir.resolve()).as_posix()
    return {
        "id": asset_id,
        "type": asset_type,
        "source": safe_rel_path(source, project),
        "sourceSha256": sha256_file(source),
        "output": f"figures/{rel_out}",
        "outputSha256": sha256_file(out_path),
        "sourceRasterSize": [full_w, full_h],
        "cropBox": list(crop_box) if crop_box else None,
        "width": final_w,
        "height": final_h,
        "note": item.get("note", ""),
    }


def main() -> int:
    args = parse_args()
    if args.dpi <= 0 or args.max_texture <= 0:
        print("错误：--dpi 与 --max-texture 必须为正整数。", file=sys.stderr)
        return 2

    project = args.project.expanduser().resolve()
    manifest_path = args.manifest.expanduser().resolve()
    if not manifest_path.is_file():
        print(f"错误：素材清单文件不存在：{manifest_path}", file=sys.stderr)
        return 2

    try:
        spec = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"错误：读取或解析素材清单 JSON 失败（{manifest_path.name}）：{exc}", file=sys.stderr)
        return 2
    assets = spec.get("assets", [])
    if not isinstance(assets, list) or not assets:
        print("错误：素材清单中未定义非空 assets 列表。", file=sys.stderr)
        return 2

    figures_dir = project / "public" / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)
    raw_manifest_out = figures_dir / "asset-manifest.json"
    if raw_manifest_out.is_symlink():
        print("错误：固定输出清单 public/figures/asset-manifest.json 为符号链接，拒绝写入或覆写外部文件。", file=sys.stderr)
        return 1
    out_manifest = resolve_safe_output(figures_dir, "asset-manifest.json", "asset-manifest")

    records = []
    try:
        planned = preflight_assets(assets, project, figures_dir, manifest_path, out_manifest)
        for item, asset_id, source, out_path, asset_type in planned:
            rec = process_planned_asset(
                item, asset_id, source, out_path, asset_type, args.dpi, args.max_texture, project, figures_dir
            )
            records.append(rec)
            print(f"[OK] {rec['id']}: {rec['output']} ({rec['width']}x{rec['height']})")
    except Exception as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1

    # 同目录临时文件原子替换写入清单，绝不原地覆写潜在硬链接目标
    payload = json.dumps({"assets": records}, ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".asset-manifest-", suffix=".tmp", dir=str(figures_dir))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.replace(str(tmp_path), str(out_manifest))
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise
    print(f"成功：已导出 {len(records)} 项素材，脱敏清单写入 {out_manifest.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
