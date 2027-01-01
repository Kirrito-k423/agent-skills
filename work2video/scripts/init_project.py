#!/usr/bin/env python3
"""初始化 work2video 独立 Remotion 视频工程。"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path


MARKER_FILE = ".work2video-project"
MARKER_CONTENT = {
    "skill": "work2video",
    "marker": "work2video-project",
    "schema": 1,
}

PRESET_META = {
    "paper": {
        "workType": "paper",
        "title": "技术论文成果展示",
        "subtitle": "从核心痛点到实验证据",
        "totalFrames": 1620,
    },
    "iteration": {
        "workType": "iteration",
        "title": "工作版本演进对比",
        "subtitle": "以真实改动与同口径数据说话",
        "totalFrames": 1200,
    },
    "engineering": {
        "workType": "engineering",
        "title": "工程系统技术汇报",
        "subtitle": "瓶颈定位、架构演进与落地收益",
        "totalFrames": 1800,
    },
}


class ChineseArgumentParser(argparse.ArgumentParser):
    """输出完整中文帮助与参数错误提示。"""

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


def parse_args() -> argparse.Namespace:
    parser = ChineseArgumentParser(
        add_help=False,
        description="复制 work2video Remotion 模板并同步初始化四份核心契约文件。",
    )
    parser._positionals.title = "位置参数"
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示此帮助信息并退出")
    parser.add_argument("--out", required=True, type=Path, help="目标视频工程目录")
    parser.add_argument(
        "--preset",
        choices=sorted(PRESET_META.keys()),
        default="paper",
        help="作品预设类型：paper（论文）/ iteration（迭代）/ engineering（工程）",
    )
    parser.add_argument("--title", default=None, help="视频主标题")
    parser.add_argument("--subtitle", default=None, help="视频副标题")
    parser.add_argument("--output-name", default=None, help="输出 MP4 文件基名（不含路径分隔符）")
    parser.add_argument("--width", type=int, default=1920, help="成片宽度（默认 1920）")
    parser.add_argument("--height", type=int, default=1080, help="成片高度（默认 1080）")
    parser.add_argument("--fps", type=int, default=30, help="成片帧率（默认 30）")
    parser.add_argument("--bpm", type=int, default=120, help="节拍 BPM（默认 120）")
    parser.add_argument("--seed", type=int, default=950, help="确定性随机种子（默认 950）")
    parser.add_argument("--total-frames", type=int, default=None, help="总帧数（默认按预设，且不少于 30 帧）")
    parser.add_argument("--evidence-label", default="实验验证结果", help="证据口径标签")
    parser.add_argument("--force", action="store_true", help="仅允许覆盖已带有效 .work2video-project 标识的旧工程目录")
    return parser.parse_args()


def has_valid_marker(out_dir: Path) -> bool:
    """严格校验 .work2video-project 专用标记文件及其内容，不再把通用 spec/project.json 当作归属依据。"""
    marker_path = out_dir / MARKER_FILE
    if marker_path.is_symlink() or not marker_path.is_file():
        return False
    try:
        raw = marker_path.read_text(encoding="utf-8").strip()
    except OSError:
        return False
    if raw == "work2video-project":
        return True
    try:
        data = json.loads(raw)
    except Exception:
        return False
    return (
        isinstance(data, dict)
        and data.get("skill") == "work2video"
        and data.get("marker") == "work2video-project"
    )


def is_safe_overwrite_target(out_dir: Path, raw_out: Path | None = None) -> tuple[bool, str]:
    """拒绝删除符号链接、根目录、用户主目录、Git 仓库根或缺少有效专用标记的非 work2video 目录。"""
    if raw_out is not None and raw_out.is_symlink():
        return False, f"拒绝覆盖符号链接目标目录：{raw_out}"
    if out_dir.is_symlink():
        return False, f"拒绝覆盖符号链接目标目录：{out_dir}"
    resolved = out_dir.resolve()
    home = Path.home().resolve()
    forbidden = {Path("/").resolve(), home, home.parent, Path.cwd().resolve()}
    if resolved in forbidden or len(resolved.parts) <= 2:
        return False, f"拒绝删除系统或高危目录：{resolved}"
    if (resolved / ".git").exists():
        return False, f"拒绝覆盖含 .git 的仓库目录：{resolved}"
    if not has_valid_marker(resolved):
        return False, (
            f"目标目录缺少有效的 {MARKER_FILE} 专用标记文件，拒绝使用 --force 删除：{resolved}"
        )
    return True, ""


def probe_tools() -> dict[str, str]:
    checks = ["node", "npm", "pnpm", "python3", "pdftoppm", "rsvg-convert", "ffmpeg", "ffprobe"]
    result: dict[str, str] = {}
    for cmd in checks:
        found = shutil.which(cmd)
        result[cmd] = "已安装" if found else "未安装"
    chrome_candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        shutil.which("google-chrome") or "",
        shutil.which("chromium") or "",
    ]
    chrome_found = next((p for p in chrome_candidates if p and Path(p).exists()), "")
    result["chrome"] = "已检测到本机浏览器" if chrome_found else "未检测到（Remotion 将自动下载 headless-shell）"
    return result


def main() -> int:
    args = parse_args()

    # 1. 在触碰任何磁盘目录前，完成全部参数合法性校验
    if args.width <= 0 or args.height <= 0 or args.fps <= 0 or args.bpm <= 0:
        print("错误：width、height、fps 与 bpm 必须为正整数。", file=sys.stderr)
        return 2

    preset = PRESET_META[args.preset]
    total_frames = int(args.total_frames if args.total_frames is not None else preset["totalFrames"])
    if total_frames < 30:
        print("错误：--total-frames 不能小于 30 帧。", file=sys.stderr)
        return 2

    raw_out = args.out.expanduser()
    if raw_out.is_symlink():
        print(f"错误：目标路径为符号链接，拒绝写入或覆盖：{raw_out}", file=sys.stderr)
        return 2

    out_dir = raw_out.resolve()
    out_name = out_dir.name if args.output_name is None else args.output_name
    if any(ch in out_name for ch in ("/", "\\", "..")) or not out_name.strip() or out_name.strip() != out_name:
        print(f"错误：--output-name 非法（禁止路径分隔符、首尾空白或空值）：{out_name!r}", file=sys.stderr)
        return 2

    script_dir = Path(__file__).resolve().parent
    template_dir = script_dir.parent / "assets" / "template"
    if not template_dir.is_dir():
        print(f"错误：未找到模板目录：{template_dir}", file=sys.stderr)
        return 2

    # 2. 检查现有目标目录安全性，确认无误后再执行清理
    if out_dir.exists():
        if not out_dir.is_dir():
            print(f"错误：目标路径不是普通目录：{out_dir}", file=sys.stderr)
            return 2
        if any(out_dir.iterdir()):
            if not args.force:
                print(
                    f"错误：目标目录已存在且非空：{out_dir}。如需重建已有 work2video 工程请传入 --force。",
                    file=sys.stderr,
                )
                return 2
            safe, reason = is_safe_overwrite_target(out_dir, raw_out=raw_out)
            if not safe:
                print(f"错误：{reason}", file=sys.stderr)
                return 2
            shutil.rmtree(out_dir)

    shutil.copytree(template_dir, out_dir, dirs_exist_ok=True)
    (out_dir / MARKER_FILE).write_text(
        json.dumps(MARKER_CONTENT, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "public" / "figures").mkdir(parents=True, exist_ok=True)
    (out_dir / "public" / "audio").mkdir(parents=True, exist_ok=True)
    (out_dir / "out" / "qa").mkdir(parents=True, exist_ok=True)

    # 3. 同步 project.json
    project_spec = {
        "id": "WorkFilm",
        "title": args.title or preset["title"],
        "subtitle": args.subtitle or preset["subtitle"],
        "workType": preset["workType"],
        "evidenceLabel": args.evidence_label,
        "width": args.width,
        "height": args.height,
        "fps": args.fps,
        "bpm": args.bpm,
        "seed": args.seed,
        "totalFrames": total_frames,
        "posterFrame": max(0, total_frames - 30),
        "outputBaseName": out_name,
    }
    (out_dir / "spec" / "project.json").write_text(
        json.dumps(project_spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # 4. 同步 shots.json，确保默认时间轴严密闭合覆盖 [0, totalFrames)
    shots_spec = {
        "fps": args.fps,
        "bpm": args.bpm,
        "shots": [
            {
                "id": "S01",
                "from": 0,
                "duration": total_frames,
                "hold": min(60, max(30, total_frames // 5)),
                "card": "ConstraintHook",
                "headline": project_spec["title"],
                "qaFrames": [
                    min(total_frames - 1, max(1, total_frames // 5)),
                    min(total_frames - 1, total_frames // 2),
                    max(0, total_frames - 15),
                ],
                "evidenceIds": [],
            }
        ],
    }
    (out_dir / "spec" / "shots.json").write_text(
        json.dumps(shots_spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # 5. 同步 audio.json 的 bpm 与 seed，确保与 project.json 严格一致
    audio_spec = {
        "bpm": args.bpm,
        "sampleRate": 48000,
        "seed": args.seed,
        "aacOffsetFrames": 0,
        "bgm": {
            "gainDb": -6.0,
            "sections": [
                {"shot": "S01", "energy": 0.55, "kick": "sparse", "hat": False, "pad": 0.7}
            ],
        },
        "sfx": [
            {
                "shot": "S01",
                "offset": min(45, max(0, total_frames - 25)),
                "type": "impact",
                "gainDb": -4.8,
                "durationFrames": 20,
                "duckBgmDb": 5.0,
                "action": "主标题落定",
            }
        ],
    }
    (out_dir / "spec" / "audio.json").write_text(
        json.dumps(audio_spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    tools = probe_tools()
    print(f"成功：已初始化 work2video 工程 -> {out_dir}")
    print(f"时间轴已闭合：totalFrames={total_frames}（{total_frames / args.fps:.2f}s @ {args.fps}fps, {args.bpm} BPM, seed={args.seed}）")
    print("本机工具链检测：")
    for k, v in tools.items():
        print(f"  - {k:12s}: {v}")
    if tools["ffmpeg"] == "未安装":
        print("提示：系统 PATH 未发现 ffmpeg，完成 npm install 后 scripts/review.py 与 render.mjs 将自动回退至 Remotion 内置 compositor。")
    print("下一步：在工程目录执行 npm install，随后配置 spec/*.json、运行 synth_audio.py 并开始分镜实现。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
