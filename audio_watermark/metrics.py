"""Metrics: definitions are explicit and missing measurements remain missing."""
from __future__ import annotations
import math
import numpy as np
from scipy.signal import resample_poly


def snr(reference, estimate):
    r, e = np.asarray(reference, float).ravel(), np.asarray(estimate, float).ravel()
    if not r.size or r.shape != e.shape:
        raise ValueError("SNR requires non-empty aligned signals")
    power, error = float(r @ r), float((r-e) @ (r-e))
    if error == 0:
        return float("inf")
    if power == 0:
        return float("nan")  # no signal power; not a quality score
    return float(10*np.log10(power/error))


def bit_error_rate(reference, estimate):
    r, e = np.asarray(reference).ravel(), np.asarray(estimate).ravel()
    if r.shape != e.shape or not r.size:
        raise ValueError("BER requires equal-length non-empty bit arrays")
    return float(np.mean(r != e))


def confusion(truth, predicted):
    truth, predicted = np.asarray(truth, bool), np.asarray(predicted, bool)
    if truth.shape != predicted.shape or truth.ndim != 1 or not truth.size:
        raise ValueError("aligned non-empty frame masks required")
    tp = int(np.sum(truth & predicted)); fp = int(np.sum(~truth & predicted))
    fn = int(np.sum(truth & ~predicted)); tn = int(np.sum(~truth & ~predicted))
    def ratio(a, b): return a/b if b else None
    return dict(tp=tp, fp=fp, fn=fn, tn=tn, precision=ratio(tp, tp+fp),
                recall=ratio(tp, tp+fn), fpr=ratio(fp, fp+tn),
                f1=ratio(2*tp, 2*tp+fp+fn), iou=ratio(tp, tp+fp+fn))


def frame_detection_summary(detections):
    total = sum(len(d.frames) for d in detections)
    flagged = sum(d.n_tampered_frames for d in detections)
    return dict(n_frames=total, n_flagged_frames=flagged, n_groups=len(detections),
                n_flagged_groups=sum(d.group_tampered for d in detections),
                frame_flag_rate=flagged/total if total else None)


def speech_scores(reference, estimate, sr):
    """PESQ is measured at 16k; no MOS/ABX numbers are manufactured."""
    from math import gcd
    r, e = np.asarray(reference, float), np.asarray(estimate, float)
    result = {"pesq": None, "stoi": None, "pesq_eval_sr": 16000}
    for name in ("pesq", "stoi"):
        try:
            if name == "pesq":
                from pesq import pesq
                g = gcd(sr, 16000)
                a = resample_poly(r, 16000//g, sr//g)
                b = resample_poly(e, 16000//g, sr//g)
                score = float(pesq(16000, a, b, "wb"))
            else:
                from pystoi import stoi
                score = float(stoi(r, e, sr, extended=False))
            result[name] = score if math.isfinite(score) else None
            result[name+"_status"] = "ok" if math.isfinite(score) else "undefined"
        except ImportError:
            result[name+"_status"] = "not installed (optional)"
        except Exception as exc:
            result[name+"_status"] = f"unavailable: {type(exc).__name__}: {exc}"
    return result


def log_spectral_distance(reference, estimate, sr, n_fft=1024, hop=256):
    """Mean log-spectral distance in dB; sensitive to tonal/musical artefacts."""
    r, e = np.asarray(reference, float).ravel(), np.asarray(estimate, float).ravel()
    if r.shape != e.shape or not r.size:
        raise ValueError("LSD requires aligned non-empty signals")
    if len(r) < n_fft:
        r = np.pad(r, (0, n_fft - len(r)))
        e = np.pad(e, (0, n_fft - len(e)))
    frames = [(a, b) for a in range(0, len(r) - n_fft + 1, hop)
              for b in [a] if True]
    acc = []
    for start, _ in frames:
        R = np.abs(np.fft.rfft(r[start:start+n_fft] * np.hanning(n_fft)))
        E = np.abs(np.fft.rfft(e[start:start+n_fft] * np.hanning(n_fft)))
        lr = 20 * np.log10(R + 1e-10)
        le = 20 * np.log10(E + 1e-10)
        acc.append(np.sqrt(np.mean((lr - le) ** 2)))
    return float(np.mean(acc))


def boundary_jump_ratio(signal, frame_len):
    """Mean frame-boundary step divided by the mean within-frame step."""
    x = np.asarray(signal, float).ravel()
    if len(x) <= frame_len:
        return 0.0
    usable = len(x) // frame_len
    frames = x[:usable*frame_len].reshape(usable, frame_len)
    jumps = np.abs(frames[1:, 0] - frames[:-1, -1])
    inner = np.abs(np.diff(x[:usable*frame_len]))
    denom = float(np.mean(inner)) if inner.size else 0.0
    return float(np.mean(jumps) / denom) if denom > 0 else 0.0


def pesq_score(reference, estimate, sr):
    return speech_scores(reference, estimate, sr)["pesq"]


def stoi_score(reference, estimate, sr):
    return speech_scores(reference, estimate, sr)["stoi"]
