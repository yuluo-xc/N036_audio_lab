"""Measure the cost of alpha_normalize under MP3 64k and MP3+tamper."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from audio_watermark.attacks import apply_attack  # noqa: E402
from audio_watermark.config import Config  # noqa: E402
from audio_watermark.detect import detect_signal  # noqa: E402
from audio_watermark.embed import embed_signal  # noqa: E402
from audio_watermark.framing import chronological_flags  # noqa: E402
from audio_watermark.pipeline import preset, read_audio  # noqa: E402
from audio_watermark.recover import detect_and_recover  # noqa: E402


def region_snr(original, estimate, mask):
    a = original[mask].astype(float)
    b = estimate[mask].astype(float)
    noise = np.sum((a - b) ** 2)
    power = np.sum(a ** 2)
    return 10 * np.log10(power / noise) if noise > 0 and power > 0 else 0.0


def align(x, n):
    if len(x) >= n:
        return x[:n]
    return np.pad(x, (0, n - len(x)))


def main():
    for corpus in ("test", "cet4"):
        paths = sorted((ROOT / f"data/prepared_{corpus}/audio").glob("*.wav"))[:6]
        for tag, overrides in (("off", {"alpha_normalize": False}),
                               ("t05", {"alpha_normalize": True, "alpha_target_rms": 0.05})):
            cfg = Config.from_dict({**preset("best_balanced").to_dict(), **overrides})
            mism, sync_fail, flags = [], [], []
            before, after, recall, fpr = [], [], [], []
            for p in paths:
                x, _, _ = read_audio(p, target_sr=cfg.sr)
                y, _ = embed_signal(x, cfg)
                mp3 = align(apply_attack(y, cfg, {"kind": "mp3", "bitrate": 64, "seed": 31}).signal, len(y))
                det, _ = detect_signal(mp3, cfg)
                frames = [f for g in det for f in g.frames]
                mism.append(np.mean([f.mismatch for f in frames]))
                sync_fail.append(np.mean([not f.sync_ok for f in frames]))
                flags.append(float(chronological_flags(det, cfg).mean()))

                res = apply_attack(mp3, cfg, {"kind": "random_frames", "ratio": 0.2, "seed": 31})
                att = res.signal
                truth = res.sample_mask
                rec, _, _ = detect_and_recover(att, cfg)
                before.append(region_snr(x, att[:len(x)], truth[:len(x)]))
                after.append(region_snr(x, rec[:len(x)], truth[:len(x)]))

            gain = [a - b for a, b in zip(after, before)]
            print(f"{corpus:5s} {tag:4s} xor_mismatch={np.mean(mism):6.1f} "
                  f"sync_fail={np.mean(sync_fail):.3f} mp3_fpr={np.mean(flags):.3f} "
                  f"gain20={np.mean(gain):+.3f} dB")


if __name__ == "__main__":
    main()
