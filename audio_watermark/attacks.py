"""Controlled attacks with evaluation-only ground truth and coordinate semantics."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
import tempfile
import numpy as np
from scipy.signal import butter, sosfiltfilt, resample_poly
from .config import Config
from .framing import frame_order


class AttackUnavailable(RuntimeError):
    """An optional codec/tool is unavailable; record a skip, not a success."""


@dataclass
class AttackResult:
    signal: np.ndarray
    sample_mask: np.ndarray | None
    details: dict

    @property
    def aligned(self):
        return bool(self.details["aligned"])


def replace_segment(x, start, length, replacement=None, seed=0):
    x = np.asarray(x, float).copy()
    if length <= 0 or start < 0 or start+length > x.size: raise ValueError("invalid segment")
    if replacement is None:
        replacement = np.random.default_rng(seed).normal(0, max(np.std(x), 0.01), length)
    if len(replacement) != length: raise ValueError("replacement length mismatch")
    x[start:start+length] = replacement
    return x


def delete_segment(x, start, length):
    if length <= 0 or start < 0 or start+length > len(x): raise ValueError("invalid segment")
    return np.concatenate([x[:start], x[start+length:]])


def insert_segment(x, start, segment):
    if not 0 <= start <= len(x): raise ValueError("invalid insertion point")
    return np.concatenate([x[:start], segment, x[start:]])


def shear_segment(x, start, length, shift):
    rest = delete_segment(x, start, length)
    return insert_segment(rest, int(np.clip(start+shift, 0, len(rest))), x[start:start+length])


def codec_roundtrip(x, sr, codec, bitrate):
    from .io import write_audio, read_audio
    exe = shutil.which("ffmpeg")
    if not exe: raise AttackUnavailable("FFmpeg not installed; see docs/EXPERIMENTS.md §1")
    if codec not in ("mp3", "aac", "opus") or bitrate not in (16, 32, 64, 96, 128, 192):
        raise ValueError("unsupported codec or bitrate")
    encoders = {"mp3": ("libmp3lame", "mp3"), "aac": ("aac", "m4a"), "opus": ("libopus", "ogg")}
    encoder, ext = encoders[codec]
    with tempfile.TemporaryDirectory(prefix="n036-codec-") as temp:
        root = Path(temp); source = root/"source.wav"; encoded = root/f"coded.{ext}"; decoded = root/"decoded.wav"
        write_audio(source, x, sr)
        commands = [
            [exe, "-nostdin", "-v", "error", "-y", "-i", str(source), "-c:a", encoder, "-b:a", f"{bitrate}k", str(encoded)],
            [exe, "-nostdin", "-v", "error", "-y", "-i", str(encoded), "-ar", str(sr), "-c:a", "pcm_f32le", str(decoded)],
        ]
        for command in commands:
            try:
                subprocess.run(command, capture_output=True, check=True, timeout=60)
            except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
                detail = getattr(exc, "stderr", b"") or b""
                raise AttackUnavailable(f"FFmpeg {codec} unavailable/failed: {detail.decode(errors='replace')[-500:]}") from exc
        y, _, _ = read_audio(decoded, max_seconds=125)
        return y


def apply_attack(x, cfg: Config, spec: dict, valid_samples=None):
    x = np.asarray(x, float)
    n = int(valid_samples if valid_samples is not None else x.size)
    if not 0 < n <= x.size: raise ValueError("invalid original sample count")
    kind = spec.get("kind", "none")
    seed = int(spec.get("seed", 0)); rng = np.random.default_rng(seed)
    ratio = float(spec.get("ratio", 0.2))
    if not np.isfinite(ratio) or not 0 <= ratio <= 1: raise ValueError("attack ratio must be in [0,1]")
    y = x.copy(); mask = np.zeros(x.size, bool)
    details = {**spec, "kind": kind, "aligned": True, "coordinate_system": "original_samples", "input_samples": len(x)}
    if kind in ("silence", "replace", "delete", "insert"):
        if "start_seconds" in spec or "end_seconds" in spec:
            start = int(float(spec.get("start_seconds", 0))*cfg.sr)
            stop = int(float(spec.get("end_seconds", n/cfg.sr))*cfg.sr)
            if not 0 <= start < stop <= n: raise ValueError("time range must lie within original audio")
        else:
            length = int(round(ratio*n))
            start = int(rng.integers(0, n-length+1)); stop = start+length
        mask[start:stop] = True
        if kind == "silence": y[start:stop] = 0
        if kind == "replace":
            y[start:stop] = rng.normal(0, max(np.std(x[:n]), 0.01), stop-start)
        if kind == "delete" and stop > start: y = delete_segment(x, start, stop-start)
        if kind == "insert" and stop > start:
            y = insert_segment(x, start, rng.normal(0, max(np.std(x[:n]), 0.01), stop-start))
        details["edit_interval"] = [start, stop]
        if kind == "delete":
            details["mapping_segments"] = [[0, start, 0], [start, len(y), stop]]
        if kind == "insert":
            details["mapping_segments"] = [[0, start, 0], [start, stop, None], [stop, len(y), start]]
    elif kind in ("random_frames", "distributed"):
        total = len(x)//cfg.frame_len
        eligible = np.arange((n+cfg.frame_len-1)//cfg.frame_len)
        if kind == "random_frames":
            chosen = rng.choice(eligible, size=int(round(len(eligible)*ratio)), replace=False)
        else:
            per_group = int(spec.get("frames_per_group", 1))
            if not 0 <= per_group <= cfg.frames_per_group: raise ValueError("invalid frames_per_group attack budget")
            chosen = frame_order(total, cfg).reshape(-1, cfg.frames_per_group)[:, :per_group].ravel()
        for j in chosen:
            start, stop = int(j)*cfg.frame_len, min((int(j)+1)*cfg.frame_len, n)
            if start < stop: y[start:stop] = 0; mask[start:stop] = True
    elif kind == "gain":
        gain = float(spec.get("gain", 0.8))
        if not np.isfinite(gain) or not 0.1 <= gain <= 2: raise ValueError("gain must be 0.1..2")
        y *= gain
    elif kind == "noise":
        db = float(spec.get("snr_db", 30))
        if not np.isfinite(db) or not 0 <= db <= 80: raise ValueError("noise SNR must be 0..80 dB")
        power = float(np.mean(x*x))
        y += rng.normal(0, np.sqrt(power/(10**(db/10))), len(x))
    elif kind == "lowpass":
        cutoff = float(spec.get("cutoff_hz", 3000))
        if not 0 < cutoff < cfg.sr/2: raise ValueError("lowpass cutoff must be below Nyquist")
        y = sosfiltfilt(butter(5, cutoff, fs=cfg.sr, output="sos"), x)
    elif kind in ("resample", "resample_updown"):
        from math import gcd
        default_target = cfg.sr * 2 if kind == "resample_updown" else 8000
        target = int(spec.get("target_sr", default_target))
        allowed = (8000, 16000, 22050, 32000, 48000, 88200, 96000)
        if target not in allowed and target != cfg.sr * 2:
            raise ValueError(f"unsupported intermediate sample rate: {target}")
        g = gcd(cfg.sr, target)
        y = resample_poly(resample_poly(x, target//g, cfg.sr//g), cfg.sr//g, target//g)[:len(x)]
        details["target_sr"] = target
        details["resample_direction"] = "up_then_down" if target > cfg.sr else "down_then_up"
    elif kind in ("mp3", "aac", "opus"):
        y = codec_roundtrip(x, cfg.sr, kind, int(spec.get("bitrate", 64)))
        if cfg.codec_gain_compensation != 1.0:
            y = y * cfg.codec_gain_compensation
        encoded_len = len(x)
        if len(y) > encoded_len and len(y) - encoded_len <= 2048:
            surplus = len(y) - encoded_len
            y = y[:encoded_len]
            details["alignment_note"] = f"trimmed {surplus} decoder padding samples"
        else:
            details["alignment_note"] = "decoder native length; no reference-based delay compensation"
    elif kind != "none":
        raise ValueError(f"unknown attack {kind}")
    if not len(y): raise ValueError("attack removed the complete audio")
    details["aligned"] = len(y) == len(x) and kind not in ("delete", "insert")
    details["output_samples"] = len(y)
    details["actual_modified_fraction"] = float(np.mean(mask[:n]))
    if not details["aligned"]:
        mask = None
        details["note"] = "length/grid change: blind resynchronization not implemented; recovery/pointwise metrics unsupported"
    return AttackResult(y, mask, details)


def random_segment_tamper(x, ratio, kind="replace", seed=0):
    return apply_attack(np.asarray(x), Config(), {"kind": kind, "ratio": ratio, "seed": seed}).signal
