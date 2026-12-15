"""HTTP adapter for the algorithm research platform (method contract 1.0).

The platform (lym-lab/algorithm_research_frontend) posts multipart/form-data
with one audio file, ``method_id`` and a JSON ``parameters`` string, and
expects ``{"message": ..., "artifacts": [{"kind", "label", "filename", "url"}]}``.
This adapter validates the documented parameter subset and reuses the same
embedding -> controlled tamper -> blind detection -> grouped recovery pipeline
as the local web UI, CLI and experiments.  Nothing is sent to any third party.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np

from .detect import detect_signal
from .io import json_ready, read_audio, save_json
from .pipeline import (attack_file, blind_codec_gain, embed_file, evaluate_case,
                       preset, receive_file)

PLATFORM_METHOD_ID = "group_n036_audio_watermark"
PRESET_NAMES = ("paper_faithful", "best_balanced", "best_recovery")
TAMPER_TYPES = ("zero_range", "random_frames", "replace", "none")
MAX_SECONDS = 30
DEFAULTS = {"preset": "paper_faithful", "tamper_type": "zero_range",
            "tamper_start": 0.3, "tamper_end": 0.6, "tamper_ratio": 0.2}
PUBLIC_FILES = ("watermarked.wav", "attacked.wav", "recovered.wav",
                "detection_recovery.png", "report.json")

ARTIFACT_KINDS = {
    "watermarked.wav": ("audio", "含水印音频（嵌入参考值后）"),
    "attacked.wav": ("audio", "模拟篡改后的音频（仅演示场景）"),
    "recovered.wav": ("audio", "恢复结果（估计，不保证优于被篡改音频）"),
    "detection_recovery.png": ("image", "检测定位与恢复对比图"),
    "report.json": ("json", "检测与恢复报告"),
}


class PlatformInputError(ValueError):
    """Invalid upload/parameters; surfaced to the platform as {"error": ...}."""


def parse_parameters(raw):
    """Validate the documented platform parameter subset; unknown keys fail."""
    if raw is None or raw == "":
        raw = "{}"
    if isinstance(raw, str):
        try:
            obj = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError as exc:
            raise PlatformInputError("parameters 不是合法的 JSON 字符串") from exc
    else:
        obj = raw
    if not isinstance(obj, dict):
        raise PlatformInputError("parameters 必须是 JSON 对象")
    unknown = sorted(set(obj) - set(DEFAULTS))
    if unknown:
        raise PlatformInputError("不支持的参数：" + "、".join(unknown))
    out = {"preset": DEFAULTS["preset"], "tamper_type": DEFAULTS["tamper_type"]}
    preset_name = str(obj.get("preset", DEFAULTS["preset"]))
    if preset_name not in PRESET_NAMES:
        raise PlatformInputError("preset 必须是 " + " / ".join(PRESET_NAMES) + " 之一")
    out["preset"] = preset_name
    tamper = str(obj.get("tamper_type", DEFAULTS["tamper_type"]))
    if tamper not in TAMPER_TYPES:
        raise PlatformInputError("tamper_type 必须是 " + " / ".join(TAMPER_TYPES) + " 之一")
    out["tamper_type"] = tamper
    for key in ("tamper_start", "tamper_end", "tamper_ratio"):
        value = obj.get(key, DEFAULTS[key])
        try:
            value = float(value)
        except (TypeError, ValueError) as exc:
            raise PlatformInputError(f"{key} 必须是数字") from exc
        if not np.isfinite(value):
            raise PlatformInputError(f"{key} 必须是有限数字")
        out[key] = value
    if not 0.05 <= out["tamper_ratio"] <= 0.6:
        raise PlatformInputError("tamper_ratio 须在 0.05–0.6 之间（随机帧/替换攻击的损坏比例）")
    if not 0.0 <= out["tamper_start"] < out["tamper_end"] <= float(MAX_SECONDS):
        raise PlatformInputError("tamper_start / tamper_end 须满足 0 ≤ 起点 < 终点 ≤ 30 秒")
    return out


def _describe_audio_error(exc):
    """把底层解码/校验异常翻译成面向平台用户的中文说明。"""
    text = str(exc)
    low = text.lower()
    if ("format not recognised" in low or "unknown format" in low
            or "error opening" in low or "libsndfile" in low):
        return ("无法读取该音频文件：请使用 WAV / FLAC / MP3 / OGG / AIFF 等常见格式"
                "（不支持 M4A / AAC / AMR / WMA 等需要 ffmpeg 的容器）；"
                "单文件 ≤10 MB、时长 ≤30 秒。")
    if "non-empty" in low or "channels" in low or "30s" in low:
        return "音频不可用：需为非空、时长 ≤30 秒、声道数 ≤8 的文件（建议 5 秒左右短语音）。"
    return f"无法读取音频文件：{text}"


def _tamper_spec(params, duration):
    kind = params["tamper_type"]
    if kind == "none":
        return None
    if kind == "zero_range":
        if params["tamper_end"] > duration + 1e-9:
            raise PlatformInputError(
                f"区间置零终点 {params['tamper_end']:.2f} 秒超过音频时长 {duration:.2f} 秒，请缩短区间")
        return {"kind": "silence", "start_seconds": params["tamper_start"],
                "end_seconds": params["tamper_end"], "seed": 0}
    if kind == "random_frames":
        return {"kind": "random_frames", "ratio": params["tamper_ratio"], "seed": 0}
    return {"kind": "replace", "ratio": params["tamper_ratio"], "seed": 0}


def _compact_frames(frames, limit=400):
    flagged = [f for f in frames if f.get("tampered")]
    return [{"frame": f.get("frame"), "start_seconds": round(float(f.get("start_seconds", 0)), 3),
             "end_seconds": round(float(f.get("end_seconds", 0)), 3),
             "mismatch_bits": f.get("mismatch_bits")} for f in flagged[:limit]]


def _intervals(frames):
    """Merge consecutive flagged frames into [start, end] second ranges."""
    spans = []
    for f in frames:
        if not f.get("tampered"):
            continue
        a, b = float(f.get("start_seconds", 0)), float(f.get("end_seconds", 0))
        if spans and abs(a - spans[-1][1]) < 1e-6:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    return [[round(a, 3), round(b, 3)] for a, b in spans]


def run_platform_job(source, job, params):
    """Run embed -> (optional) controlled tamper -> detect -> recover in ``job``.

    Returns ``{"message", "artifacts": [{"kind","label","filename","name"}], "report"}``.
    Public files are copied to the job root under their fixed public names.
    """
    job = Path(job)
    cfg = preset(params["preset"])
    try:
        x, sr, conversion = read_audio(source, prepare=True, target_sr=cfg.sr, max_seconds=MAX_SECONDS)
    except Exception as exc:
        raise PlatformInputError(_describe_audio_error(exc)) from exc
    duration = len(x) / float(cfg.sr)
    spec = _tamper_spec(params, duration)

    embed_dir, attack_dir, receive_dir, plot_dir = job / "embed", job / "attack", job / "receive", job / "plot"
    embed = embed_file(source, embed_dir, cfg)
    meta = embed_dir / "metadata.json"
    attack = None
    metrics = None
    if spec is None:
        rec = receive_file(embed_dir / "watermarked.wav", meta, receive_dir, recover=False)
    else:
        attack = attack_file(embed_dir / "watermarked.wav", meta, attack_dir, spec)
        rec = receive_file(attack_dir / "attacked.wav", meta, receive_dir, recover=True)
        if rec.get("status") == "ok":
            from .plotting import plot_case
            original, _, _ = read_audio(embed_dir / "original.wav", target_sr=cfg.sr)
            watermarked, _, _ = read_audio(embed_dir / "watermarked.wav", target_sr=cfg.sr, max_seconds=121)
            attacked_stored, _, _ = read_audio(attack_dir / "attacked.wav", target_sr=cfg.sr, max_seconds=121)
            recovered, _, _ = read_audio(receive_dir / "recovered.wav", target_sr=cfg.sr, max_seconds=121)
            detections, _ = detect_signal(blind_codec_gain(attacked_stored, cfg), cfg)
            metrics = evaluate_case(original, watermarked, attacked_stored, recovered, detections, cfg,
                                    attack.sample_mask, speech=False)
            plot_case(plot_dir, original, watermarked[:len(original)], attacked_stored[:len(original)],
                      recovered[:len(original)], cfg.sr, rec.get("frames", []))

    # Publish a fixed, whitelisted set of result files at the job root.
    public = []
    if (embed_dir / "watermarked.wav").is_file():
        shutil.copyfile(embed_dir / "watermarked.wav", job / "watermarked.wav")
        public.append("watermarked.wav")
    if attack is not None and (attack_dir / "attacked.wav").is_file():
        shutil.copyfile(attack_dir / "attacked.wav", job / "attacked.wav")
        public.append("attacked.wav")
    if attack is not None and rec.get("status") == "ok" and (receive_dir / "recovered.wav").is_file():
        shutil.copyfile(receive_dir / "recovered.wav", job / "recovered.wav")
        public.append("recovered.wav")
    if (plot_dir / "waveforms.png").is_file():
        shutil.copyfile(plot_dir / "waveforms.png", job / "detection_recovery.png")
        public.append("detection_recovery.png")

    frames = rec.get("frames", [])
    report = {
        "method_id": PLATFORM_METHOD_ID,
        "demo_notice": "受控演示：篡改由本服务按所选参数模拟；恢复结果为估计，不保证优于被篡改音频；"
                       "指标仅在存在真值掩码的模拟场景下计算，不等于真实取证结论。",
        "preset": {"name": params["preset"], "frame_len": cfg.frame_len,
                   "frames_per_group": cfg.frames_per_group, "refs_per_group": cfg.refs_per_group,
                   "bits_per_ref": cfg.bits_per_ref, "q": cfg.q, "r_max": cfg.r_max,
                   "recovery_solver": cfg.recovery_solver, "tamper_threshold": cfg.tamper_threshold,
                   "detect_tolerance": cfg.detect_tolerance, "code_primary": bool(cfg.code_primary)},
        "parameters": params,
        "audio": {"seconds": round(duration, 3), "sample_rate": cfg.sr,
                  "input_sample_rate": conversion.get("input_sr"),
                  "resampled": bool(conversion.get("resampled")),
                  "pre_embed_gain": conversion.get("pre_embed_gain")},
        "embedding": {"embedding_snr_db": embed.get("embedding_snr_db"),
                      "embed_seconds": embed.get("embed_seconds"),
                      "reference_saturation_fraction": embed.get("reference_saturation_fraction")},
        "tamper": attack.details if attack is not None else {"kind": "none"},
        "detection": {"status": rec.get("status"),
                      "n_frames": rec.get("n_frames"), "n_flagged_frames": rec.get("n_flagged_frames"),
                      "n_groups": rec.get("n_groups"), "n_flagged_groups": rec.get("n_flagged_groups"),
                      "frame_flag_rate": rec.get("frame_flag_rate"),
                      "flagged_intervals_seconds": _intervals(frames),
                      "flagged_frames": _compact_frames(frames)},
        "recovery": {"status": rec.get("status"), "elapsed_seconds": rec.get("elapsed_seconds"),
                     "recovery_groups": rec.get("recovery_groups", []),
                     "note": "恢复仅在组内被判定篡改的帧数超过组阈值时触发；恢复音频为算法估计。"},
        "metrics": metrics,
    }
    save_json(job / "report.json", report)
    public.append("report.json")

    artifacts = []
    for name in PUBLIC_FILES:
        if name in public:
            kind, label = ARTIFACT_KINDS[name]
            artifacts.append({"kind": kind, "label": label, "filename": name, "name": name})
    if spec is None:
        message = f"已完成嵌入与盲检测（preset={params['preset']}，未模拟篡改）。"
    elif rec.get("status") == "ok":
        message = (f"已完成嵌入、模拟篡改（{params['tamper_type']}）、帧级定位与组级恢复"
                   f"（preset={params['preset']}）。恢复结果为估计，详见 report.json。")
    else:
        message = (f"已完成嵌入与模拟篡改（{params['tamper_type']}），但检测/恢复未完成："
                   f"{rec.get('status')}（{rec.get('reason', '')}）。")
    return {"message": message, "artifacts": artifacts, "report": json_ready(report)}
