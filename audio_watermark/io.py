"""Bounded audio I/O and JSON serialization; no hidden receiver preprocessing."""
from __future__ import annotations
import hashlib
import json
import math
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
import soundfile as sf

MAX_SECONDS = 120


def json_ready(obj):
    if isinstance(obj, dict):
        return {str(k): json_ready(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [json_ready(v) for v in obj]
    if isinstance(obj, np.ndarray): return json_ready(obj.tolist())
    if isinstance(obj, np.generic): return json_ready(obj.item())
    if isinstance(obj, float) and not math.isfinite(obj): return None
    if isinstance(obj, Path): return str(obj)
    return obj


def save_json(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(json_ready(value), ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()


def read_audio(path, *, prepare=False, target_sr=None, max_seconds=MAX_SECONDS):
    info = sf.info(str(path))
    if info.frames <= 0 or info.samplerate <= 0 or info.duration > max_seconds or info.channels > 8:
        raise ValueError(f"audio must be non-empty, <= {max_seconds}s and <=8 channels")
    x, sr = sf.read(str(path), dtype="float64", always_2d=True)
    if not np.isfinite(x).all(): raise ValueError("audio contains NaN/Inf")
    if not prepare and x.shape[1] != 1:
        raise ValueError("receiver requires mono watermarked audio; do not downmix after embedding")
    x = x.mean(axis=1) if prepare else x[:, 0]
    conversion = {"input_sr": sr, "input_channels": info.channels, "resampled": False, "input_peak": float(np.max(np.abs(x)))}
    if target_sr and sr != target_sr:
        if not prepare: raise ValueError(f"sampling rate {sr} differs from configuration {target_sr}")
        g = math.gcd(sr, target_sr)
        x = resample_poly(x, target_sr//g, sr//g)
        sr = target_sr; conversion["resampled"] = True
    # Peak headroom only BEFORE embedding. Record the exact applied gain.
    gain = min(1., 0.9 / max(float(np.max(np.abs(x))), 1e-12)) if prepare else 1.
    conversion["pre_embed_gain"] = gain
    return x*gain, sr, conversion


def write_audio(path, x, sr, subtype="FLOAT", *, allow_clip=False):
    path = Path(path)
    x = np.asarray(x, float)
    if x.ndim != 1 or not x.size or not np.isfinite(x).all():
        raise ValueError("cannot write empty/non-finite/non-mono audio")
    if subtype not in ("FLOAT", "PCM_16", "PCM_24"):
        raise ValueError("WAV subtype must be FLOAT, PCM_16 or PCM_24")
    clipped = int(np.count_nonzero((x < -1) | (x >= 1))) if subtype != "FLOAT" else 0
    if clipped and not allow_clip:
        raise ValueError("PCM export would clip; choose FLOAT or reduce source amplitude before embedding")
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), x, sr, format="WAV", subtype=subtype)
    return {"subtype": subtype, "clipped_samples": clipped, "peak": float(np.max(np.abs(x)))}
