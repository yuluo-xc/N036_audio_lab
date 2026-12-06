"""Band-wise diagnosis of the recovered speech and listening clips."""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "outputs/listening_blend_20261203"
OUT = ROOT / "outputs/band_analysis_20261203"
BANDS = [(0, 1073), (1073, 2760), (2760, 5500), (5500, 11000), (11000, 22050)]
LABELS = ["0-1073", "1073-2760", "2760-5500", "5500-11000", "11000-22050"]


def bandpass(x, sr, lo, hi):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / sr)
    mask = (f >= lo) & (f < hi)
    Y = np.zeros_like(X)
    Y[mask] = X[mask]
    return np.fft.irfft(Y, n=len(x))


def fade(x, sr, ms=20):
    n = int(sr * ms / 1000)
    if 2 * n >= len(x):
        return x
    w = np.ones(len(x))
    w[:n] = np.linspace(0, 1, n)
    w[-n:] = np.linspace(1, 0, n)
    return x * w


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for corpus in ("test", "cet4"):
        src = SRC / corpus
        d = OUT / corpus
        d.mkdir()
        orig, sr = sf.read(src / "00_original.wav")
        rec, _ = sf.read(src / "02_recovered_blend0.00.wav")
        a, b = int(1.5 * sr), int(2.7 * sr)
        o, r = orig[a:b], rec[a:b]
        print(f"=== {corpus} ===")
        for (lo, hi), label in zip(BANDS, LABELS):
            ob = bandpass(o, sr, lo, hi)
            rb = bandpass(r, sr, lo, hi)
            power = np.sum(ob ** 2)
            err = np.sum((rb - ob) ** 2)
            snr = 10 * np.log10(power / err) if err > 0 and power > 0 else 0.0
            print(f"  {label:14s} band-SNR {snr:+7.2f} dB  orig_energy {power:.0f}  rec_energy {np.sum(rb**2):.0f}")
            sf.write(d / f"only_{label}_original.wav", fade(ob, sr), sr, subtype="PCM_16")
            sf.write(d / f"only_{label}_recovered.wav", fade(rb, sr), sr, subtype="PCM_16")
            sf.write(d / f"without_{label}_recovered.wav",
                     fade(r - rb, sr), sr, subtype="PCM_16")
        sf.write(d / "full_original.wav", fade(o, sr), sr, subtype="PCM_16")
        sf.write(d / "full_recovered.wav", fade(r, sr), sr, subtype="PCM_16")
    print("OUT", OUT)


if __name__ == "__main__":
    main()
