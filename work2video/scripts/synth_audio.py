#!/usr/bin/env python3
"""离线确定性合成 48kHz 立体声电影系 SFX、极简科技节拍 BGM 与精确线性母带 mix.wav，严格校验事件边界与叠加峰值。"""

from __future__ import annotations

import argparse
import array
import hashlib
import json
import math
import os
import random
import sys
import wave
from pathlib import Path


ALLOWED_SFX_TYPES = {"riser", "impact", "whoosh", "tick", "shimmer", "paper", "lock"}
ALLOWED_KICK_MODES = {"full", "sparse", "none"}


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


def db_to_lin(db: float) -> float:
    return 10.0 ** (db / 20.0)


def lin_to_db(val: float) -> float:
    if val <= 1e-9:
        return -120.0
    return 20.0 * math.log10(val)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_rel_path(target: Path, project: Path) -> str:
    try:
        return os.path.relpath(str(target), str(project)).replace("\\", "/")
    except Exception:
        return target.name


def soft_limit(x: float, knee: float = 0.56, ceiling: float = 0.72) -> float:
    """平滑限幅，保留充分余量以避免多轨叠加及 AAC 编码后峰值越过 -1.0 dBFS。"""
    ax = abs(x)
    if ax <= knee:
        return x
    excess = (ax - knee) / max(1e-6, ceiling - knee)
    shaped = knee + (ceiling - knee) * math.tanh(excess)
    return shaped if x >= 0 else -shaped


def synth_sfx_event(kind: str, n_samples: int, sr: int, seed: int) -> tuple[list[float], list[float]]:
    """生成单条确定性立体声电影系 SFX。"""
    if kind not in ALLOWED_SFX_TYPES:
        raise ValueError(f"不支持的 SFX 类型：{kind!r}（允许：{sorted(ALLOWED_SFX_TYPES)}）")

    rng = random.Random(seed)
    left = [0.0] * n_samples
    right = [0.0] * n_samples
    dur = max(1e-4, n_samples / sr)
    two_pi = 2.0 * math.pi

    if kind == "impact":
        phase = 0.0
        lp = 0.0
        for i in range(n_samples):
            t = i / sr
            u = i / n_samples
            freq = 38.0 + 82.0 * math.exp(-t * 16.0)
            phase += two_pi * freq / sr
            sub = math.sin(phase) * math.exp(-t * 5.2) * (1.0 - math.exp(-t * 320.0))
            noise = rng.uniform(-1.0, 1.0)
            lp = lp + 0.14 * (noise - lp)
            transient = lp * math.exp(-t * 36.0) * 0.65
            body = math.sin(two_pi * 165.0 * t) * math.exp(-t * 18.0) * 0.22
            fade = min(1.0, (1.0 - u) * 8.0)
            v = (sub * 0.85 + transient + body) * fade
            left[i] = v * 0.98
            right[i] = v * 1.02

    elif kind == "riser":
        lp1 = 0.0
        lp2 = 0.0
        phase = 0.0
        for i in range(n_samples):
            u = i / n_samples
            env = (u ** 2.3) * min(1.0, (1.0 - u) * 28.0)
            cutoff = 240.0 * ((4600.0 / 240.0) ** u)
            alpha = min(0.85, (two_pi * cutoff / sr) / (1.0 + two_pi * cutoff / sr))
            n = rng.uniform(-1.0, 1.0)
            lp1 += alpha * (n - lp1)
            lp2 += (alpha * 0.35) * (lp1 - lp2)
            bp = (lp1 - lp2) * 2.2
            tone_f = 110.0 * (3.2 ** u)
            phase += two_pi * tone_f / sr
            tone = math.sin(phase) * 0.28
            pan = 0.5 + 0.25 * math.sin(u * math.pi)
            v = (bp * 0.78 + tone) * env
            left[i] = v * (1.0 - pan * 0.3)
            right[i] = v * (0.7 + pan * 0.3)

    elif kind == "whoosh":
        lp1 = 0.0
        lp2 = 0.0
        for i in range(n_samples):
            u = i / n_samples
            env = math.sin(math.pi * (u ** 0.78)) ** 1.6
            cutoff = 380.0 + 2600.0 * math.sin(math.pi * u)
            alpha = min(0.8, (two_pi * cutoff / sr) / (1.0 + two_pi * cutoff / sr))
            n = rng.uniform(-1.0, 1.0)
            lp1 += alpha * (n - lp1)
            lp2 += (alpha * 0.45) * (lp1 - lp2)
            v = (lp1 - lp2) * 2.4 * env
            pan = 0.25 + 0.5 * u
            left[i] = v * math.cos(pan * math.pi * 0.5) * 1.2
            right[i] = v * math.sin(pan * math.pi * 0.5) * 1.2

    elif kind == "tick":
        base_f = 1480.0 if (seed % 2 == 0) else 1720.0
        for i in range(n_samples):
            t = i / sr
            click = rng.uniform(-1.0, 1.0) * math.exp(-t * 480.0) * 0.55
            metal = (
                math.sin(two_pi * base_f * t) * 0.45
                + math.sin(two_pi * (base_f * 1.53) * t) * 0.25
            ) * math.exp(-t * 95.0)
            v = (click + metal) * (1.0 - math.exp(-t * 1800.0))
            left[i] = v
            right[i] = v * 0.96

    elif kind == "lock":
        gap = int(0.022 * sr)
        for i in range(n_samples):
            t = i / sr
            a = (
                math.sin(two_pi * 240.0 * t) * 0.6
                + math.sin(two_pi * 920.0 * t) * 0.3
                + rng.uniform(-1.0, 1.0) * 0.25 * math.exp(-t * 320.0)
            ) * math.exp(-t * 68.0)
            b = 0.0
            if i >= gap:
                t2 = (i - gap) / sr
                b = (
                    math.sin(two_pi * 340.0 * t2) * 0.5
                    + math.sin(two_pi * 1380.0 * t2) * 0.42
                    + rng.uniform(-1.0, 1.0) * 0.2 * math.exp(-t2 * 380.0)
                ) * math.exp(-t2 * 52.0)
            v = (a + b) * (1.0 - math.exp(-t * 900.0))
            left[i] = v * 0.97
            right[i] = v * 1.03

    elif kind == "paper":
        lp1 = 0.0
        lp2 = 0.0
        for i in range(n_samples):
            t = i / sr
            u = i / n_samples
            env = (math.sin(math.pi * u) ** 1.2) * math.exp(-t * 2.8)
            n = rng.uniform(-1.0, 1.0)
            lp1 += 0.32 * (n - lp1)
            lp2 += 0.09 * (lp1 - lp2)
            brush = (lp1 - lp2) * 1.9
            thump = math.sin(two_pi * 155.0 * t) * math.exp(-t * 42.0) * 0.28
            v = (brush * 0.72 + thump) * env
            left[i] = v * 1.04
            right[i] = v * 0.96

    else:  # shimmer
        freqs = (880.0, 1318.5, 1975.5, 2793.8)
        amps = (0.34, 0.28, 0.22, 0.14)
        for i in range(n_samples):
            t = i / sr
            u = i / n_samples
            env = (1.0 - math.exp(-t * 40.0)) * math.exp(-t * (4.2 / max(0.3, dur))) * min(1.0, (1.0 - u) * 10.0)
            sl = 0.0
            sr_v = 0.0
            for idx, (f, a) in enumerate(zip(freqs, amps)):
                sl += a * math.sin(two_pi * (f + idx * 0.7) * t)
                sr_v += a * math.sin(two_pi * (f - idx * 0.7) * t)
            left[i] = sl * env * 0.75
            right[i] = sr_v * env * 0.75

    return left, right


def build_bar_stems(sr: int, bpm: int, seed: int) -> dict[str, tuple[list[float], list[float]]]:
    """预合成 1 小节（4 拍）各声部基底，随后按镜头能量动态组合。"""
    beat_samps = int(round(sr * 60.0 / bpm))
    bar_samps = beat_samps * 4
    two_pi = 2.0 * math.pi
    rng = random.Random(seed + 404)

    # 四拍沉稳底鼓与半速稀疏底鼓
    kick_full_l = [0.0] * bar_samps
    kick_sparse_l = [0.0] * bar_samps
    kick_len = min(int(0.24 * sr), beat_samps)
    kick_one = [0.0] * kick_len
    phase = 0.0
    for i in range(kick_len):
        t = i / sr
        f = 42.0 + 78.0 * math.exp(-t * 28.0)
        phase += two_pi * f / sr
        click = math.sin(two_pi * 1100.0 * t) * math.exp(-t * 160.0) * 0.14
        kick_one[i] = (math.sin(phase) * math.exp(-t * 11.5) + click) * (1.0 - math.exp(-t * 500.0))

    for b in range(4):
        base = b * beat_samps
        accent = 1.0 if b in (0, 2) else 0.86
        for i in range(kick_len):
            kick_full_l[base + i] += kick_one[i] * accent
            if b in (0, 2):
                kick_sparse_l[base + i] += kick_one[i] * (0.95 if b == 0 else 0.72)

    # 轻切分高频踩镲（反拍弱拍点缀）
    hat_l = [0.0] * bar_samps
    hat_r = [0.0] * bar_samps
    step = beat_samps // 2
    hat_len = int(0.055 * sr)
    for s in range(8):
        if s % 2 == 0:
            continue
        base = s * step
        prev = 0.0
        amp = 0.28 if s in (1, 5) else 0.22
        pan = 0.42 if (s % 4 == 1) else 0.58
        for i in range(min(hat_len, bar_samps - base)):
            t = i / sr
            n = rng.uniform(-1.0, 1.0)
            hp = n - prev * 0.82
            prev = n
            v = hp * math.exp(-t * 82.0) * amp
            hat_l[base + i] += v * (1.0 - pan * 0.4)
            hat_r[base + i] += v * (0.6 + pan * 0.4)

    # 深空极简脉冲低音与科技和声铺底（D 小九和弦，频率量化到小节整数周期无缝拼接）
    pad_l = [0.0] * bar_samps
    pad_r = [0.0] * bar_samps
    bar_dur = bar_samps / sr

    def qfreq(f: float) -> float:
        return round(f * bar_dur) / bar_dur

    sub_f = qfreq(73.42)
    fifth_f = qfreq(110.0)
    mid_f = qfreq(220.0)
    ninth_f = qfreq(329.63)
    pulse_f = qfreq(bpm / 60.0 * 2.0)

    for i in range(bar_samps):
        t = i / sr
        sidechain = 1.0 - 0.35 * math.exp(-((i % beat_samps) / sr) * 14.0)
        pulse = 0.65 + 0.35 * math.sin(two_pi * pulse_f * t - math.pi * 0.5)
        bass = (math.sin(two_pi * sub_f * t) * 0.55 + math.sin(two_pi * fifth_f * t) * 0.22) * pulse * sidechain
        chord_l = (math.sin(two_pi * mid_f * t) * 0.16 + math.sin(two_pi * ninth_f * t + 0.3) * 0.11) * sidechain
        chord_r = (math.sin(two_pi * mid_f * t + 0.18) * 0.16 + math.sin(two_pi * ninth_f * t + 0.8) * 0.11) * sidechain
        pad_l[i] = bass + chord_l
        pad_r[i] = bass + chord_r

    return {
        "kick_full": (kick_full_l, kick_full_l),
        "kick_sparse": (kick_sparse_l, kick_sparse_l),
        "hat": (hat_l, hat_r),
        "pad": (pad_l, pad_r),
    }


def write_stereo_wav(
    path: Path,
    left: list[float],
    right: list[float],
    sr: int,
    project: Path,
    knee: float | None = 0.56,
    ceiling: float | None = 0.72,
) -> tuple[dict, list[float], list[float]]:
    n = len(left)
    pcm = array.array("h")
    out_l = [0.0] * n
    out_r = [0.0] * n
    peak = 0.0
    sum_sq = 0.0
    apply_limit = knee is not None and ceiling is not None
    for i in range(n):
        lv = soft_limit(left[i], knee=knee, ceiling=ceiling) if apply_limit else max(-1.0, min(1.0, left[i]))
        rv = soft_limit(right[i], knee=knee, ceiling=ceiling) if apply_limit else max(-1.0, min(1.0, right[i]))
        out_l[i] = lv
        out_r[i] = rv
        peak = max(peak, abs(lv), abs(rv))
        sum_sq += lv * lv + rv * rv
        pcm.append(max(-32767, min(32767, int(round(lv * 32767.0)))))
        pcm.append(max(-32767, min(32767, int(round(rv * 32767.0)))))
    if sys.byteorder == "big":
        pcm.byteswap()
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    rms = math.sqrt(sum_sq / max(1, 2 * n))
    meta = {
        "file": safe_rel_path(path, project),
        "sha256": sha256_file(path),
        "durationSec": round(n / sr, 4),
        "sampleRate": sr,
        "peakDbfs": round(lin_to_db(peak), 2),
        "rmsDbfs": round(lin_to_db(rms), 2),
    }
    return meta, out_l, out_r


def parse_args() -> argparse.Namespace:
    parser = ChineseArgumentParser(
        add_help=False,
        description="根据 spec/shots.json 与 spec/audio.json 离线确定性合成 bgm.wav、sfx.wav 与 mix.wav。",
    )
    parser._positionals.title = "位置参数"
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示此帮助信息并退出")
    parser.add_argument("--project", required=True, type=Path, help="视频工程根目录")
    parser.add_argument("--sample-rate", type=int, default=None, help="覆盖采样率（默认读 spec/audio.json 或 48000）")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    project = args.project.expanduser().resolve()
    try:
        project_spec = json.loads((project / "spec" / "project.json").read_text(encoding="utf-8"))
        shots_spec = json.loads((project / "spec" / "shots.json").read_text(encoding="utf-8"))
        audio_spec = json.loads((project / "spec" / "audio.json").read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        print(f"错误：缺少工程契约文件：{safe_rel_path(Path(exc.filename), project) if exc.filename else exc}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"错误：读取或解析工程契约 JSON 失败：{exc}", file=sys.stderr)
        return 2

    fps = int(project_spec.get("fps", 30))
    bpm = int(audio_spec.get("bpm", project_spec.get("bpm", 120)))
    sr = int(args.sample_rate or audio_spec.get("sampleRate", 48000))
    seed = int(audio_spec.get("seed", project_spec.get("seed", 950)))
    total_frames = int(project_spec["totalFrames"])
    aac_offset_frames = float(audio_spec.get("aacOffsetFrames", 0.0))

    if fps <= 0 or bpm <= 0 or sr <= 0 or total_frames <= 0:
        print("错误：fps、bpm、sampleRate 与 totalFrames 必须为正数。", file=sys.stderr)
        return 1
    if not math.isfinite(aac_offset_frames) or aac_offset_frames < 0.0 or aac_offset_frames > 5.0:
        print(f"错误：aacOffsetFrames 超出合理范围 [0, 5]：{aac_offset_frames}", file=sys.stderr)
        return 1

    samples_per_frame = sr / float(fps)
    total_samples = int(round(total_frames * samples_per_frame))
    shot_map = {s["id"]: s for s in shots_spec["shots"]}

    # 1. 合成零偏移标准 SFX 母轨（严格校验镜头存在性、音效类型、镜头内边界与总时长边界）
    sfx_l = [0.0] * total_samples
    sfx_r = [0.0] * total_samples
    duck_curve = [1.0] * total_samples
    placed_events = []

    for idx, ev in enumerate(audio_spec.get("sfx", [])):
        sid = ev.get("shot")
        if sid not in shot_map:
            print(f"错误：第 {idx} 条 SFX 引用了不存在的镜头 ID：{sid!r}", file=sys.stderr)
            return 1
        kind = str(ev.get("type", ""))
        if kind not in ALLOWED_SFX_TYPES:
            print(f"错误：第 {idx} 条 SFX 类型非法：{kind!r}（仅允许 {sorted(ALLOWED_SFX_TYPES)}）", file=sys.stderr)
            return 1

        shot = shot_map[sid]
        shot_from = float(shot["from"])
        shot_dur = float(shot["duration"])
        offset = float(ev.get("offset", 0))
        if not math.isfinite(offset) or offset < 0.0 or offset >= shot_dur:
            print(
                f"错误：第 {idx} 条 SFX（{sid}+{offset}）起点超出所属镜头范围 [0, {shot_dur})",
                file=sys.stderr,
            )
            return 1

        raw_dur = ev.get("durationFrames", 14)
        if not isinstance(raw_dur, int) or isinstance(raw_dur, bool) or raw_dur <= 0:
            print(
                f"错误：第 {idx} 条 SFX durationFrames 必须为正整数（禁止小数或布尔值）：{raw_dur!r}",
                file=sys.stderr,
            )
            return 1
        dur_frames = raw_dur
        if offset + dur_frames > shot_dur:
            print(
                f"错误：第 {idx} 条 SFX（{sid}+{offset}，持续 {dur_frames}f）超出所属镜头时长 {shot_dur}f",
                file=sys.stderr,
            )
            return 1

        nominal_frame = shot_from + offset
        if nominal_frame < 0 or nominal_frame + dur_frames > total_frames:
            print(
                f"错误：第 {idx} 条 SFX（{sid}+{offset}，持续 {dur_frames}f）超出全片总帧数范围 [0, {total_frames}]",
                file=sys.stderr,
            )
            return 1

        abs_frame = max(0.0, nominal_frame - aac_offset_frames)
        start_sample = int(round(abs_frame * samples_per_frame))
        ev_samples = max(64, int(round(dur_frames * samples_per_frame)))
        ev_seed = int(ev.get("seed", seed * 100 + idx * 17 + 3))
        gain = db_to_lin(float(ev.get("gainDb", -4.5)))

        el, er = synth_sfx_event(kind, ev_samples, sr, ev_seed)
        end_sample = min(total_samples, start_sample + ev_samples)
        for i in range(end_sample - start_sample):
            sfx_l[start_sample + i] += el[i] * gain
            sfx_r[start_sample + i] += er[i] * gain

        duck_db = float(ev.get("duckBgmDb", 3.5 if kind in ("impact", "lock") else 0.0))
        if duck_db > 0.0:
            duck_min = db_to_lin(-duck_db)
            duck_len = min(total_samples - start_sample, int(0.45 * sr))
            att = max(1, int(0.015 * sr))
            for i in range(duck_len):
                if i < att:
                    g = 1.0 - (1.0 - duck_min) * (i / att)
                else:
                    u = (i - att) / max(1, duck_len - att)
                    g = duck_min + (1.0 - duck_min) * (u ** 0.7)
                if g < duck_curve[start_sample + i]:
                    duck_curve[start_sample + i] = g

        placed_events.append({
            "shot": sid,
            "offsetFrames": offset,
            "nominalFrame": round(nominal_frame, 2),
            "effectiveFrame": round(abs_frame, 2),
            "startSample": start_sample,
            "type": kind,
            "durationFrames": dur_frames,
            "gainDb": ev.get("gainDb", -4.5),
            "action": ev.get("action", ""),
        })

    # 2. 合成按镜头能量分段的 BGM 母轨
    bgm_cfg = audio_spec.get("bgm", {})
    bgm_gain = db_to_lin(float(bgm_cfg.get("gainDb", -10.5)))
    stems = build_bar_stems(sr, bpm, seed)
    bar_samps = len(stems["pad"][0])

    bgm_l = [0.0] * total_samples
    bgm_r = [0.0] * total_samples
    sec_by_shot = {sec["shot"]: sec for sec in bgm_cfg.get("sections", [])}

    fade_in_samps = int(0.35 * sr)
    fade_out_samps = int(2.0 * sr)

    for shot in shots_spec["shots"]:
        s0 = max(0, int(round(shot["from"] * samples_per_frame)))
        s1 = min(total_samples, int(round((shot["from"] + shot["duration"]) * samples_per_frame)))
        sec = sec_by_shot.get(shot["id"], {"energy": 0.65, "kick": "full", "hat": True, "pad": 0.7})
        energy = float(sec.get("energy", 0.65))
        kick_mode = str(sec.get("kick", "full"))
        if kick_mode not in ALLOWED_KICK_MODES:
            print(f"错误：镜头 {shot['id']} 的 kick 模式非法：{kick_mode!r}", file=sys.stderr)
            return 1
        use_hat = bool(sec.get("hat", True))
        pad_lvl = float(sec.get("pad", 0.7))

        xfade = int(0.18 * sr)
        kf_l, kf_r = stems["kick_full"]
        ks_l, ks_r = stems["kick_sparse"]
        ht_l, ht_r = stems["hat"]
        pd_l, pd_r = stems["pad"]

        for i in range(s0, s1):
            bi = i % bar_samps
            vl = pd_l[bi] * pad_lvl * (0.6 + 0.4 * energy)
            vr = pd_r[bi] * pad_lvl * (0.6 + 0.4 * energy)
            if kick_mode == "full":
                vl += kf_l[bi] * (0.55 + 0.45 * energy)
                vr += kf_r[bi] * (0.55 + 0.45 * energy)
            elif kick_mode == "sparse":
                vl += ks_l[bi] * (0.50 + 0.35 * energy)
                vr += ks_r[bi] * (0.50 + 0.35 * energy)
            if use_hat:
                vl += ht_l[bi] * (0.45 + 0.55 * energy)
                vr += ht_r[bi] * (0.45 + 0.55 * energy)

            edge = 1.0
            if s0 > 0 and i - s0 < xfade:
                edge = 0.75 + 0.25 * ((i - s0) / xfade)
            bgm_l[i] = vl * bgm_gain * duck_curve[i] * edge
            bgm_r[i] = vr * bgm_gain * duck_curve[i] * edge

    for i in range(min(fade_in_samps, total_samples)):
        g = i / float(fade_in_samps)
        bgm_l[i] *= g
        bgm_r[i] *= g
    out_start = max(0, total_samples - fade_out_samps)
    for i in range(out_start, total_samples):
        g = (total_samples - i) / float(max(1, total_samples - out_start))
        g = g * g
        bgm_l[i] *= g
        bgm_r[i] *= g

    audio_dir = project / "public" / "audio"
    bgm_knee = float(bgm_cfg.get("knee", 0.24))
    bgm_ceiling = float(bgm_cfg.get("ceiling", 0.35))
    bgm_meta, lim_bgm_l, lim_bgm_r = write_stereo_wav(
        audio_dir / "bgm.wav", bgm_l, bgm_r, sr, project, knee=bgm_knee, ceiling=bgm_ceiling
    )
    sfx_meta, lim_sfx_l, lim_sfx_r = write_stereo_wav(
        audio_dir / "sfx.wav", sfx_l, sfx_r, sr, project, knee=0.45, ceiling=0.56
    )

    # 3. 写出严格线性相加的 mix.wav（不再做二次限幅），供统一 FFmpeg 零滞后封装主成片使用
    mix_l = [lim_bgm_l[i] + lim_sfx_l[i] for i in range(total_samples)]
    mix_r = [lim_bgm_r[i] + lim_sfx_r[i] for i in range(total_samples)]
    raw_linear_peak = max((max(abs(mix_l[i]), abs(mix_r[i])) for i in range(total_samples)), default=0.0)
    if raw_linear_peak >= 0.891:  # > -1.0 dBFS 告警拦截，避免 AAC 编码产生过冲削波
        print(
            f"错误：双轨线性叠加峰值过高（{lin_to_db(raw_linear_peak):.2f} dBFS >= -1.0 dBFS），请适当调低 bgm/sfx gainDb。",
            file=sys.stderr,
        )
        return 1
    mix_meta, _, _ = write_stereo_wav(
        audio_dir / "mix.wav", mix_l, mix_r, sr, project, knee=None, ceiling=None
    )

    report = {
        "fps": fps,
        "bpm": bpm,
        "sampleRate": sr,
        "seed": seed,
        "totalFrames": total_frames,
        "aacOffsetFrames": aac_offset_frames,
        "bgm": bgm_meta,
        "sfx": sfx_meta,
        "mix": mix_meta,
        "actualLinearMixPeakDbfs": mix_meta["peakDbfs"],
        "actualLinearMixRmsDbfs": mix_meta["rmsDbfs"],
        "eventsCount": len(placed_events),
        "events": placed_events,
    }
    report_path = project / "out" / "audio-report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"成功：已离线合成音频（{total_frames} 帧 @ {fps}fps, {bpm} BPM, {sr}Hz, 偏移补偿 {aac_offset_frames}f）")
    print(f"  - BGM: {bgm_meta['file']} (峰值 {bgm_meta['peakDbfs']} dBFS, RMS {bgm_meta['rmsDbfs']} dBFS)")
    print(f"  - SFX: {sfx_meta['file']} (峰值 {sfx_meta['peakDbfs']} dBFS, 共 {len(placed_events)} 个事件)")
    print(f"  - MIX: {mix_meta['file']} (真实线性叠加峰值 {mix_meta['peakDbfs']} dBFS, RMS {mix_meta['rmsDbfs']} dBFS)")
    print(f"  - 脱敏音频报告：{safe_rel_path(report_path, project)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
