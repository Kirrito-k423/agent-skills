#!/usr/bin/env python3
"""全面核验双版本成片（编码、帧数、双版视频流一致性、全样本峰值/RMS、ebur128 与音画零滞后同步），清理旧帧并生成脱敏体检报告与拼图。"""

from __future__ import annotations

import argparse
import array
import glob
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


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


def safe_rel_path(target: Path, project: Path) -> str:
    try:
        resolved = target.resolve()
        proj_res = project.resolve()
        try:
            return resolved.relative_to(proj_res).as_posix()
        except ValueError:
            rel = os.path.relpath(str(resolved), str(proj_res)).replace("\\", "/")
            home_user = Path.home().name
            if home_user and (f"/{home_user}/" in rel or rel.startswith(f"{home_user}/")):
                return resolved.name
            return rel
    except Exception:
        return target.name


def find_media_tool(name: str, explicit: str | None, project: Path) -> str:
    if explicit:
        return explicit
    found = shutil.which(name)
    if found:
        return found
    pattern = str(project / "node_modules" / "@remotion" / "compositor-*" / name)
    matches = sorted(glob.glob(pattern))
    for m in matches:
        p = Path(m)
        if p.is_file():
            return str(p)
    raise FileNotFoundError(
        f"未找到 {name}（既不在系统 PATH，也不在工程 node_modules/@remotion/compositor-*）。"
    )


def media_env(tool_path: str) -> dict[str, str]:
    env = os.environ.copy()
    tool_dir = str(Path(tool_path).resolve().parent)
    for var in ("DYLD_LIBRARY_PATH", "LD_LIBRARY_PATH"):
        prev = env.get(var, "")
        env[var] = f"{tool_dir}:{prev}" if prev else tool_dir
    return env


def ffprobe_json(ffprobe: str, video_path: Path) -> dict:
    cmd = [ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(video_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, env=media_env(ffprobe))
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe 检测失败（{video_path.name}）：{proc.stderr.strip()}")
    return json.loads(proc.stdout)


def summarize_probe(data: dict) -> dict:
    v_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), {})
    fmt = data.get("format", {})
    return {
        "width": int(v_stream.get("width", 0)),
        "height": int(v_stream.get("height", 0)),
        "videoCodec": v_stream.get("codec_name", ""),
        "fps": v_stream.get("r_frame_rate", ""),
        "nbFrames": int(v_stream["nb_frames"]) if str(v_stream.get("nb_frames", "")).isdigit() else None,
        "durationSec": round(float(fmt.get("duration", 0.0)), 4),
        "audioDurationSec": round(float(a_stream.get("duration", fmt.get("duration", 0.0))), 4),
        "sizeBytes": int(fmt.get("size", 0)),
        "audioCodec": a_stream.get("codec_name", ""),
        "sampleRate": int(a_stream["sample_rate"]) if str(a_stream.get("sample_rate", "")).isdigit() else None,
        "channels": int(a_stream.get("channels", 0)),
    }


def video_stream_sha256(ffmpeg: str, video_path: Path) -> str | None:
    """提取无损原始 H.264 视频比特流并计算 SHA-256，严格证明双版本视频轨 100% 逐帧像素一致。"""
    proc = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(video_path), "-map", "0:v:0", "-c:v", "copy", "-f", "h264", "-"],
        capture_output=True,
        env=media_env(ffmpeg),
    )
    if proc.returncode == 0 and len(proc.stdout) > 0:
        return hashlib.sha256(proc.stdout).hexdigest()
    return None


def read_wav_stereo_pcm(wav_path: Path) -> tuple[array.array, int, int]:
    with wave.open(str(wav_path), "rb") as wf:
        ch = wf.getnchannels()
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    pcm = array.array("h")
    pcm.frombytes(raw[: len(raw) - (len(raw) % 2)])
    if sys.byteorder == "big":
        pcm.byteswap()
    return pcm, sr, ch


def verify_audio_sync_and_events(
    decoded_pcm: array.array,
    ref_wav: Path | None,
    sr: int,
    fps: int,
    total_frames: int,
    shots_spec: dict,
    audio_spec: dict | None,
    expect_continuous: bool,
) -> dict:
    """
    全时长立体声同步与完整性校验（防截短、防后段丢音、防缺契约漏检）：
    1. 严格核对解码采样数与母带采样数均匹配预期全片时长（允许明确编码尾部容差 <= 0.10s）；
    2. 覆盖全片多窗口立体声互相关求精确采样偏移；
    3. 按 spec/audio.json 逐一核验每一个计划 SFX 事件（禁止静默跳过越界或缺失事件，强制 eventsPassed == plannedEvents）；
    4. 按 5 等分时段核验全片立体声能量连续性。
    """
    if audio_spec is None or not isinstance(audio_spec, dict):
        return {
            "verified": False,
            "reason": "缺少有效的 spec/audio.json 音频契约，无法核验事件完整性",
            "lagSamples": None,
            "lagFrames": None,
            "correlation": None,
            "lengthMatch": False,
            "plannedEvents": 0,
            "eventsChecked": 0,
            "eventsPassed": 0,
            "failedEvents": [],
            "segmentPass": False,
        }

    if ref_wav is None or not ref_wav.is_file() or len(decoded_pcm) == 0:
        return {
            "verified": False,
            "reason": "缺少对应母带 WAV 参照文件或解码样本为空，无法验证同步与完整性",
            "lagSamples": None,
            "lagFrames": None,
            "correlation": None,
            "lengthMatch": False,
            "plannedEvents": len(audio_spec.get("sfx", [])) if isinstance(audio_spec.get("sfx"), list) else 0,
            "eventsChecked": 0,
            "eventsPassed": 0,
            "failedEvents": [],
            "segmentPass": False,
        }

    ref_pcm, ref_sr, ref_ch = read_wav_stereo_pcm(ref_wav)
    if ref_sr != sr or ref_ch != 2 or len(ref_pcm) == 0:
        return {
            "verified": False,
            "reason": f"母带参数不匹配（ref_sr={ref_sr}, sr={sr}, ref_ch={ref_ch}）",
            "lagSamples": None,
            "lagFrames": None,
            "correlation": None,
            "lengthMatch": False,
            "plannedEvents": len(audio_spec.get("sfx", [])) if isinstance(audio_spec.get("sfx"), list) else 0,
            "eventsChecked": 0,
            "eventsPassed": 0,
            "failedEvents": [],
            "segmentPass": False,
        }

    n_dec = len(decoded_pcm) // 2
    n_ref = len(ref_pcm) // 2
    expected_samples = int(round(total_frames * (sr / float(fps))))
    # 明确编码尾部容差：最多 0.10 秒（4800 采样 @ 48 kHz），任何截短（如 20s vs 54s）立即判定失败
    sample_tol = int(round(0.10 * sr))
    length_match = (
        abs(n_dec - expected_samples) <= sample_tol
        and abs(n_ref - expected_samples) <= sample_tol
        and abs(n_dec - n_ref) <= sample_tol
    )

    n_common = min(n_dec, n_ref)
    if n_common < 4096:
        return {
            "verified": False,
            "reason": "音轨样本过短，无法执行同步检验",
            "lagSamples": None,
            "lagFrames": None,
            "correlation": None,
            "lengthMatch": False,
            "plannedEvents": len(audio_spec.get("sfx", [])) if isinstance(audio_spec.get("sfx"), list) else 0,
            "eventsChecked": 0,
            "eventsPassed": 0,
            "failedEvents": [],
            "segmentPass": False,
        }

    dec_s = [((decoded_pcm[i * 2] + decoded_pcm[i * 2 + 1]) * 0.5) / 32768.0 for i in range(n_common)]
    ref_s = [((ref_pcm[i * 2] + ref_pcm[i * 2 + 1]) * 0.5) / 32768.0 for i in range(n_common)]

    def corr_full(lag: int, stride: int) -> float:
        dot = 0.0
        n1 = 0.0
        n2 = 0.0
        start = max(0, -lag)
        end = min(n_common, n_common - lag)
        for i in range(start, end, stride):
            a = ref_s[i]
            b = dec_s[i + lag]
            dot += a * b
            n1 += a * a
            n2 += b * b
        if n1 <= 1e-12 or n2 <= 1e-12:
            return 0.0
        return dot / math.sqrt(n1 * n2)

    # 全片等步长粗搜 [-3200, +3200] + 精确单采样收敛（覆盖整支视频前后全段）
    max_lag = min(3200, n_common // 4)
    coarse_stride = max(16, n_common // 24000)
    best_lag = 0
    best_corr = -2.0
    for lag in range(-max_lag, max_lag + 1, 16):
        c = corr_full(lag, stride=coarse_stride)
        if c > best_corr:
            best_corr = c
            best_lag = lag

    fine_lo = max(-max_lag, best_lag - 24)
    fine_hi = min(max_lag, best_lag + 24)
    fine_stride = max(4, n_common // 96000)
    for lag in range(fine_lo, fine_hi + 1):
        c = corr_full(lag, stride=fine_stride)
        if c > best_corr:
            best_corr = c
            best_lag = lag

    full_corr = corr_full(best_lag, stride=max(1, n_common // 240000))

    # 全片 5 等分时段立体声能量比检查（按预期全长切片，缺失尾部时段直接判失败）
    seg_count = 5
    seg_len = expected_samples // seg_count
    failed_segments: list[int] = []
    for seg_idx in range(seg_count):
        s0 = seg_idx * seg_len
        s1 = expected_samples if seg_idx == seg_count - 1 else (seg_idx + 1) * seg_len
        if s1 > n_dec + sample_tol or s1 > n_ref + sample_tol:
            failed_segments.append(seg_idx)
            continue
        e_ref = 0.0
        e_dec = 0.0
        for i in range(max(s0, -best_lag), min(s1, n_common - best_lag), 4):
            rl = ref_pcm[i * 2] / 32768.0
            rr = ref_pcm[i * 2 + 1] / 32768.0
            dl = decoded_pcm[(i + best_lag) * 2] / 32768.0
            dr = decoded_pcm[(i + best_lag) * 2 + 1] / 32768.0
            e_ref += rl * rl + rr * rr
            e_dec += dl * dl + dr * dr
        if e_ref > 1e-6:
            rms_ratio = math.sqrt(e_dec / e_ref)
            if rms_ratio < 0.50 or rms_ratio > 1.80:
                failed_segments.append(seg_idx)
        elif expect_continuous and e_dec <= 1e-9:
            failed_segments.append(seg_idx)

    # 逐事件核验 spec/audio.json 中的每一个计划 SFX 事件（严格校验 sfx 类型、镜头边界与非负偏移，禁止静默跳过或截断钳制）
    samples_per_frame = sr / float(fps)
    shot_map = {s["id"]: s for s in shots_spec.get("shots", [])}
    raw_sfx = audio_spec.get("sfx")
    if not isinstance(raw_sfx, list):
        return {
            "verified": False,
            "reason": f"spec/audio.json 中 sfx 字段必须为列表，实得 {type(raw_sfx).__name__}",
            "lengthMatch": length_match,
            "decodedSamples": n_dec,
            "referenceSamples": n_ref,
            "expectedSamples": expected_samples,
            "lagSamples": int(best_lag),
            "lagFrames": round(best_lag / samples_per_frame, 4),
            "correlation": round(full_corr, 4),
            "segmentPass": len(failed_segments) == 0,
            "failedSegments": failed_segments,
            "plannedEvents": 0,
            "eventsChecked": 0,
            "eventsPassed": 0,
            "failedEvents": [{"reason": "sfx 字段非列表"}],
        }
    sfx_events = raw_sfx
    planned_events = len(sfx_events)
    aac_offset = float(audio_spec.get("aacOffsetFrames", 0.0))
    events_checked = 0
    events_passed = 0
    failed_events: list[dict] = []
    min_ev_corr = 1.0
    min_ev_ratio = 999.0

    for idx, ev in enumerate(sfx_events):
        events_checked += 1
        if not isinstance(ev, dict):
            failed_events.append({"index": idx, "reason": "事件条目不是 JSON 对象"})
            continue
        sid = ev.get("shot")
        if sid not in shot_map:
            failed_events.append({"index": idx, "shot": sid, "reason": "引用了不存在的镜头 ID"})
            continue
        shot = shot_map[sid]
        shot_from = float(shot["from"])
        shot_dur = float(shot["duration"])
        raw_offset = ev.get("offset", 0)
        if not isinstance(raw_offset, (int, float)) or isinstance(raw_offset, bool) or not math.isfinite(float(raw_offset)):
            failed_events.append({"index": idx, "shot": sid, "reason": f"offset 非有限数值：{raw_offset!r}"})
            continue
        offset = float(raw_offset)
        raw_dur = ev.get("durationFrames", 14)
        if not isinstance(raw_dur, int) or isinstance(raw_dur, bool) or raw_dur <= 0:
            failed_events.append({"index": idx, "shot": sid, "reason": "durationFrames 非正整数"})
            continue
        if offset < 0.0 or offset >= shot_dur or offset + raw_dur > shot_dur:
            failed_events.append({
                "index": idx,
                "shot": sid,
                "offset": offset,
                "reason": f"事件偏移或时长越出所属镜头 [0, {shot_dur})",
            })
            continue
        nom_f = shot_from + offset
        if nom_f < 0.0 or nom_f + raw_dur > total_frames:
            failed_events.append({
                "index": idx,
                "shot": sid,
                "frame": round(nom_f, 2),
                "reason": f"事件越出全片帧范围 [0, {total_frames}]",
            })
            continue
        eff_f = max(0.0, nom_f - aac_offset)
        s0 = int(round(eff_f * samples_per_frame))
        s1 = s0 + int(round(raw_dur * samples_per_frame))
        if s0 < 0 or s1 > n_dec or s1 > n_ref or (s1 - s0) < 64:
            failed_events.append({
                "index": idx,
                "shot": sid,
                "frame": round(nom_f, 2),
                "reason": f"事件窗口 [{s0}, {s1}) 超出解码或母带样本范围（n_dec={n_dec}, n_ref={n_ref}）",
            })
            continue

        dot = 0.0
        n1 = 0.0
        n2 = 0.0
        for i in range(max(s0, -best_lag), min(s1, n_common - best_lag)):
            rl = ref_pcm[i * 2] / 32768.0
            rr = ref_pcm[i * 2 + 1] / 32768.0
            dl = decoded_pcm[(i + best_lag) * 2] / 32768.0
            dr = decoded_pcm[(i + best_lag) * 2 + 1] / 32768.0
            dot += rl * dl + rr * dr
            n1 += rl * rl + rr * rr
            n2 += dl * dl + dr * dr
        if n1 <= 1e-12:
            failed_events.append({"index": idx, "shot": sid, "frame": round(nom_f, 2), "reason": "母带对应窗口无能量"})
            continue
        ev_ratio = math.sqrt(n2 / n1)
        ev_corr = (dot / math.sqrt(n1 * n2)) if n2 > 1e-12 else 0.0
        min_ev_corr = min(min_ev_corr, ev_corr)
        min_ev_ratio = min(min_ev_ratio, ev_ratio)
        if ev_ratio >= 0.45 and ev_corr >= 0.55:
            events_passed += 1
        else:
            failed_events.append({
                "index": idx,
                "shot": sid,
                "frame": round(nom_f, 2),
                "rmsRatio": round(ev_ratio, 4),
                "corr": round(ev_corr, 4),
            })

    lag_frames = round(best_lag / samples_per_frame, 4)
    verified = (
        length_match
        and abs(lag_frames) <= 0.25
        and full_corr >= 0.85
        and len(failed_segments) == 0
        and events_checked == planned_events
        and events_passed == planned_events
        and len(failed_events) == 0
    )
    return {
        "verified": verified,
        "lengthMatch": length_match,
        "decodedSamples": n_dec,
        "referenceSamples": n_ref,
        "expectedSamples": expected_samples,
        "lagSamples": int(best_lag),
        "lagFrames": lag_frames,
        "correlation": round(full_corr, 4),
        "segmentPass": len(failed_segments) == 0,
        "failedSegments": failed_segments,
        "plannedEvents": planned_events,
        "eventsChecked": events_checked,
        "eventsPassed": events_passed,
        "minEventCorr": round(min_ev_corr, 4) if events_passed else None,
        "minEventRmsRatio": round(min_ev_ratio, 4) if events_passed else None,
        "failedEvents": failed_events[:10],
    }


def measure_audio(
    ffmpeg: str,
    video_path: Path,
    ref_wav: Path | None = None,
    fps: int = 30,
    total_frames: int = 0,
    shots_spec: dict | None = None,
    audio_spec: dict | None = None,
    expect_continuous: bool = True,
) -> dict:
    """始终执行全样本立体声 PCM 解码以获取精确 rmsDbfs、采样峰值与全片逐事件完整性；若 ffmpeg 支持 ebur128 则同步补充 LUFS 与 True Peak。"""
    env = media_env(ffmpeg)
    result: dict = {
        "method": "unavailable",
        "integratedLufs": None,
        "truePeakDbtp": None,
        "samplePeakDbfs": None,
        "peakDbfs": None,
        "rmsDbfs": None,
        "clipping": None,
        "sync": None,
    }

    # 1. 全量解码 16-bit 立体声 WAV，确保任何 FFmpeg 环境下均存在精确 rmsDbfs、samplePeakDbfs 与全片逐事件核验
    with tempfile.TemporaryDirectory(prefix="w2v_audio_") as td:
        tmp_wav = Path(td) / "track.wav"
        proc_wav = subprocess.run(
            [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_path), "-vn", "-f", "wav", str(tmp_wav)],
            capture_output=True,
            env=env,
        )
        if proc_wav.returncode == 0 and tmp_wav.is_file():
            pcm, sr, _ = read_wav_stereo_pcm(tmp_wav)
            n_total = len(pcm)
            if n_total == 0:
                result.update({
                    "method": "pcm_empty",
                    "samplePeakDbfs": -120.0,
                    "peakDbfs": -120.0,
                    "rmsDbfs": -120.0,
                    "clipping": False,
                    "sync": {
                        "verified": False,
                        "reason": "解码音轨为空",
                    },
                })
            else:
                peak_int = max(abs(x) for x in pcm)
                peak_db = round(20.0 * math.log10(max(1e-9, peak_int / 32768.0)), 2)
                sum_sq = sum(x * x for x in pcm)
                rms = math.sqrt(sum_sq / float(n_total)) / 32768.0
                rms_db = round(20.0 * math.log10(max(1e-9, rms)), 2)
                result.update({
                    "method": "pcm_full_decoded_peak_rms",
                    "samplePeakDbfs": peak_db,
                    "peakDbfs": peak_db,
                    "rmsDbfs": rms_db,
                    "clipping": peak_int >= 32767,
                })
                result["sync"] = verify_audio_sync_and_events(
                    pcm,
                    ref_wav,
                    sr,
                    fps,
                    total_frames,
                    shots_spec or {},
                    audio_spec,
                    expect_continuous=expect_continuous,
                )

    # 2. 若当前 FFmpeg 支持 ebur128，额外补充标准响度与 True Peak（严格截取最后一个 Summary 段），且绝不丢失 rmsDbfs
    proc_ebur = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(video_path), "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True,
        text=True,
        env=env,
    )
    out = proc_ebur.stderr
    if proc_ebur.returncode == 0 and "Summary:" in out:
        summary = out.split("Summary:")[-1]
        i_m = re.search(r"Integrated loudness:.*?I:\s*(-?[0-9.]+)\s*LUFS", summary, flags=re.S)
        tp_m = re.search(r"True peak:.*?Peak:\s*(-?[0-9.]+)\s*dBFS", summary, flags=re.S)
        if i_m and tp_m:
            tp = float(tp_m.group(1))
            result["method"] = "ebur128+pcm_full" if result["rmsDbfs"] is not None else "ebur128"
            result["integratedLufs"] = float(i_m.group(1))
            result["truePeakDbtp"] = tp
            result["peakDbfs"] = tp
            result["clipping"] = bool(tp >= -0.05 or result["clipping"])
            return result

    if result["method"] == "pcm_full_decoded_peak_rms":
        result["note"] = (
            "当前内置精简 ffmpeg 未启用 ebur128 滤镜，已全样本解码立体声 WAV 实测峰值、RMS 与同步滞后，标准 LUFS/dBTP 标记为待验证。"
        )
    elif result["method"] == "unavailable":
        result["note"] = "未能解析成片音轨电平，标记为待验证。"
    return result


def clean_pngs_in_dir(dir_path: Path) -> None:
    if not dir_path.is_dir():
        return
    for p in dir_path.glob("*.png"):
        p.unlink()


def extract_frames_from_mp4(
    ffmpeg: str,
    video_path: Path,
    frame_jobs: list[tuple[str, int]],
    out_dir: Path,
    fps: int,
) -> list[tuple[str, int, Path]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    clean_pngs_in_dir(out_dir)
    env = media_env(ffmpeg)
    extracted = []
    for shot_id, frame in frame_jobs:
        ts = frame / float(fps)
        out_png = out_dir / f"{shot_id}_f{frame:04d}.png"
        cmd = [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{ts:.6f}", "-i", str(video_path),
            "-frames:v", "1", str(out_png),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
        if proc.returncode != 0 or not out_png.is_file():
            raise RuntimeError(f"从成片抽帧失败（{shot_id} f{frame}）：{proc.stderr.strip()}")
        extracted.append((shot_id, frame, out_png))
    return extracted


def build_contact_sheet(items: list[tuple[str, int, Path]], out_path: Path, tile_w: int, cols: int, fps: int) -> None:
    if not items:
        return
    with Image.open(items[0][2]) as sample:
        sw, sh = sample.size
    tile_h = int(round(tile_w * sh / float(sw)))
    label_h = 34 if tile_w >= 480 else 28
    pad = 14
    rows = math.ceil(len(items) / cols)
    sheet_w = pad + cols * (tile_w + pad)
    sheet_h = pad + rows * (tile_h + label_h + pad)
    canvas = Image.new("RGB", (sheet_w, sheet_h), (10, 16, 28))
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 18 if tile_w >= 480 else 15)
    except Exception:
        font = ImageFont.load_default()

    for idx, (shot_id, frame, img_path) in enumerate(items):
        r, c = divmod(idx, cols)
        x = pad + c * (tile_w + pad)
        y = pad + r * (tile_h + label_h + pad)
        with Image.open(img_path) as im:
            im = im.convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
            canvas.paste(im, (x, y + label_h))
        draw.rectangle([x, y, x + tile_w, y + label_h], fill=(22, 34, 54))
        draw.text((x + 10, y + 7), f"{shot_id} | f{frame:04d} ({frame/float(fps):.2f}s)", fill=(235, 244, 255), font=font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG", optimize=True)


def parse_args() -> argparse.Namespace:
    parser = ChineseArgumentParser(
        add_help=False,
        description="核验双版本成片参数、视频流逐帧一致性、全样本音轨峰值与同步滞后，生成 1080p 与 480px 手机缩略拼图。",
    )
    parser._positionals.title = "位置参数"
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示此帮助信息并退出")
    parser.add_argument("--project", required=True, type=Path, help="视频工程根目录")
    parser.add_argument("--phone-width", type=int, default=480, help="手机模拟宽度（默认 480px）")
    parser.add_argument("--max-peak-dbfs", type=float, default=-1.0, help="音频峰值上限（默认 -1.0 dBFS）")
    parser.add_argument("--ffmpeg", default=None, help="显式指定 ffmpeg 路径")
    parser.add_argument("--ffprobe", default=None, help="显式指定 ffprobe 路径")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    project = args.project.expanduser().resolve()
    try:
        project_spec = json.loads((project / "spec" / "project.json").read_text(encoding="utf-8"))
        shots_spec = json.loads((project / "spec" / "shots.json").read_text(encoding="utf-8"))
        audio_spec = json.loads((project / "spec" / "audio.json").read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        print(f"错误：缺少必需工程契约文件：{safe_rel_path(Path(exc.filename), project) if exc.filename else exc}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"错误：读取或解析工程契约 JSON 失败：{exc}", file=sys.stderr)
        return 2

    try:
        ffmpeg = find_media_tool("ffmpeg", args.ffmpeg, project)
        ffprobe = find_media_tool("ffprobe", args.ffprobe, project)
    except FileNotFoundError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2

    base = project_spec.get("outputBaseName", "WorkFilm")
    fps = int(project_spec.get("fps", 30))
    total_frames = int(project_spec["totalFrames"])
    main_mp4 = project / "out" / f"{base}.mp4"
    sfx_mp4 = project / "out" / f"{base}-sfx.mp4"
    mix_wav = project / "public" / "audio" / "mix.wav"
    sfx_wav = project / "public" / "audio" / "sfx.wav"

    if not main_mp4.is_file():
        print(f"错误：未找到主成片：{safe_rel_path(main_mp4, project)}", file=sys.stderr)
        return 2

    main_info = summarize_probe(ffprobe_json(ffprobe, main_mp4))
    main_audio = measure_audio(
        ffmpeg,
        main_mp4,
        ref_wav=mix_wav if mix_wav.is_file() else None,
        fps=fps,
        total_frames=total_frames,
        shots_spec=shots_spec,
        audio_spec=audio_spec,
        expect_continuous=True,
    )
    main_vsha = video_stream_sha256(ffmpeg, main_mp4)

    sfx_info = summarize_probe(ffprobe_json(ffprobe, sfx_mp4)) if sfx_mp4.is_file() else None
    sfx_audio = (
        measure_audio(
            ffmpeg,
            sfx_mp4,
            ref_wav=sfx_wav if sfx_wav.is_file() else None,
            fps=fps,
            total_frames=total_frames,
            shots_spec=shots_spec,
            audio_spec=audio_spec,
            expect_continuous=False,
        )
        if sfx_mp4.is_file()
        else None
    )
    sfx_vsha = video_stream_sha256(ffmpeg, sfx_mp4) if sfx_mp4.is_file() else None

    frame_jobs: list[tuple[str, int]] = []
    for shot in shots_spec["shots"]:
        qfs = shot.get("qaFrames") or [
            shot["from"] + round(shot["duration"] * 0.25),
            shot["from"] + round(shot["duration"] * 0.6),
            max(shot["from"], shot["from"] + shot["duration"] - 15),
        ]
        for f in qfs:
            frame_jobs.append((shot["id"], max(0, min(total_frames - 1, int(f)))))

    qa_root = project / "out" / "qa"
    kf_dir = qa_root / "keyframes"
    phone_dir = qa_root / "phone"
    phone_dir.mkdir(parents=True, exist_ok=True)
    clean_pngs_in_dir(phone_dir)

    extracted = extract_frames_from_mp4(ffmpeg, main_mp4, frame_jobs, kf_dir, fps)
    phone_items = []
    for shot_id, frame, full_png in extracted:
        with Image.open(full_png) as im:
            pw = args.phone_width
            ph = int(round(pw * im.height / float(im.width)))
            p_png = phone_dir / f"{shot_id}_f{frame:04d}_{pw}w.png"
            im.convert("RGB").resize((pw, ph), Image.Resampling.LANCZOS).save(p_png, format="PNG", optimize=True)
            phone_items.append((shot_id, frame, p_png))

    build_contact_sheet(extracted, qa_root / "contact-sheet.png", tile_w=640, cols=3, fps=fps)
    build_contact_sheet(phone_items, qa_root / "phone-contact-sheet.png", tile_w=args.phone_width, cols=3, fps=fps)

    expected_dur = total_frames / float(fps)
    main_pk = main_audio.get("peakDbfs")
    sfx_pk = sfx_audio.get("peakDbfs") if sfx_audio else None
    main_rms = main_audio.get("rmsDbfs")
    sfx_rms = sfx_audio.get("rmsDbfs") if sfx_audio else None
    main_sync = main_audio.get("sync")
    sfx_sync = sfx_audio.get("sync") if sfx_audio else None

    def sync_ok(sync_obj: dict | None) -> bool:
        if not isinstance(sync_obj, dict):
            return False
        return bool(sync_obj.get("verified") is True)

    checks = {
        "resolutionMatch": (main_info["width"] == project_spec["width"] and main_info["height"] == project_spec["height"]),
        "frameCountMatch": (main_info["nbFrames"] == total_frames),
        "fpsMatch": (main_info["fps"] == f"{fps}/1"),
        "durationWithinTolerance": (
            abs(main_info["durationSec"] - expected_dur) <= 0.10
            and abs(main_info["audioDurationSec"] - expected_dur) <= 0.10
        ),
        "codecAndAudioSpecMatch": (
            main_info["videoCodec"] == "h264"
            and main_info["audioCodec"] == "aac"
            and main_info["sampleRate"] == 48000
            and main_info["channels"] == 2
        ),
        "audioNoClippingAndSafePeak": (
            main_audio.get("clipping") is False
            and main_pk is not None
            and main_pk <= args.max_peak_dbfs
            and (sfx_audio is None or (sfx_audio.get("clipping") is False and sfx_pk is not None and sfx_pk <= args.max_peak_dbfs))
        ),
        "dualVariantExists": sfx_info is not None,
        "dualVariantParity": (
            sfx_info is not None
            and sfx_info["width"] == main_info["width"]
            and sfx_info["height"] == main_info["height"]
            and sfx_info["nbFrames"] == main_info["nbFrames"]
            and sfx_info["fps"] == main_info["fps"]
            and sfx_info["audioCodec"] == "aac"
            and sfx_info["sampleRate"] == 48000
            and sfx_info["channels"] == main_info["channels"] == 2
            and abs(sfx_info["durationSec"] - expected_dur) <= 0.10
            and abs(sfx_info["audioDurationSec"] - expected_dur) <= 0.10
            and abs(sfx_info["durationSec"] - main_info["durationSec"]) <= 0.05
            and abs(sfx_info["audioDurationSec"] - main_info["audioDurationSec"]) <= 0.05
        ),
        "dualVideoStreamIdentical": (main_vsha is not None and sfx_vsha is not None and main_vsha == sfx_vsha),
        "dualAudioDistinctAndIntact": (
            main_rms is not None
            and sfx_rms is not None
            and sfx_pk is not None
            and sfx_rms > -45.0
            and sfx_pk > -18.0
            and (main_rms - sfx_rms) >= 1.5
            and sync_ok(main_sync)
            and sync_ok(sfx_sync)
        ),
    }

    def tool_label(tool_str: str) -> str:
        tp = Path(tool_str)
        if tp.is_absolute():
            try:
                return tp.resolve().relative_to(project).as_posix()
            except ValueError:
                return tp.name
        return tool_str

    report = {
        "tools": {
            "ffmpeg": tool_label(ffmpeg),
            "ffprobe": tool_label(ffprobe),
        },
        "expected": {
            "width": project_spec["width"],
            "height": project_spec["height"],
            "fps": fps,
            "totalFrames": total_frames,
            "durationSec": expected_dur,
            "maxPeakDbfs": args.max_peak_dbfs,
        },
        "mainMp4": {
            "path": safe_rel_path(main_mp4, project),
            "videoStreamSha256": main_vsha,
            "probe": main_info,
            "audio": main_audio,
        },
        "sfxMp4": (
            {
                "path": safe_rel_path(sfx_mp4, project),
                "videoStreamSha256": sfx_vsha,
                "probe": sfx_info,
                "audio": sfx_audio,
            }
            if sfx_info
            else None
        ),
        "checks": checks,
        "allPassed": all(checks.values()),
        "keyframesCount": len(extracted),
        "contactSheet": safe_rel_path(qa_root / "contact-sheet.png", project),
        "phoneContactSheet": safe_rel_path(qa_root / "phone-contact-sheet.png", project),
    }
    report_path = qa_root / "timeline-check.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"成片体检完成：{main_mp4.name} ({main_info['width']}x{main_info['height']}, {main_info['nbFrames']} 帧, {main_info['durationSec']}s)")
    print(f"  - 主版音频：{main_audio}")
    if sfx_audio:
        print(f"  - 纯音效版：{sfx_audio}")
    print(f"  - 视频流一致：{checks['dualVideoStreamIdentical']} ({main_vsha})")
    print(f"  - 全部门禁 ({sum(checks.values())}/{len(checks)})：{checks}")
    print(f"  - 脱敏体检报告：{safe_rel_path(report_path, project)}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
