"""Build a curated listening pack for the three presets."""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import soundfile as sf

from audio_watermark.attacks import apply_attack
from audio_watermark.config import Config
from audio_watermark.embed import embed_signal
from audio_watermark.pipeline import preset, read_audio
from audio_watermark.recover import detect_and_recover

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/listening_20261203"
SAMPLES = {"test": "2f1707de11628ea8", "cet4": "f6f344658aacb665"}
PRESETS = {"02_paper_faithful": "paper_faithful",
           "03_best_recovery": "best_recovery",
           "04_best_balanced": "best_balanced"}
TAMPER = {"kind": "silence", "start_seconds": 1.5, "end_seconds": 2.7, "seed": 31}


def write(path: Path, signal: np.ndarray, sr: int) -> None:
    sf.write(path, np.clip(signal, -1.0, 1.0), sr, subtype="PCM_16")


def build(corpus: str, sample_id: str) -> None:
    dst = OUT / corpus
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    x, sr, _ = read_audio(ROOT / f"data/prepared_{corpus}/audio/{sample_id}.wav", target_sr=44100)
    n = len(x)
    gain = 0.90 / float(np.max(np.abs(x)))
    write(dst / "01_original.wav", x, sr)
    write(dst / "07_original_amplified.wav", x * gain, sr)

    for prefix, name in PRESETS.items():
        cfg = Config.from_dict(preset(name).to_dict())
        for amp, host in ((False, x), (True, x * gain)):
            y, _ = embed_signal(host, cfg)
            xp = np.pad(host, (0, len(y) - len(host)))
            tamper = apply_attack(y, cfg, TAMPER)
            rec, _, _ = detect_and_recover(tamper.signal, cfg)
            tag = prefix if not amp else prefix.replace("0", "8", 1)
            if amp:
                write(dst / f"08_amp_{prefix[3:]}_watermarked.wav", y[:n], sr)
                write(dst / f"09_amp_tamper_{prefix[3:]}.wav", tamper.signal[:n], sr)
                write(dst / f"09_amp_recovered_{prefix[3:]}.wav", rec[:n], sr)
            else:
                write(dst / f"{prefix}_watermarked.wav", y[:n], sr)
                write(dst / f"05_tamper_{prefix[3:]}.wav", tamper.signal[:n], sr)
                write(dst / f"06_recovered_{prefix[3:]}.wav", rec[:n], sr)
            emb = 10 * np.log10(np.sum(xp ** 2) / np.sum((xp - y) ** 2))
            mask = tamper.sample_mask
            before = 10 * np.log10(np.sum(xp[mask] ** 2) / np.sum((xp[mask] - tamper.signal[mask]) ** 2))
            after = 10 * np.log10(np.sum(xp[mask] ** 2) / np.sum((xp[mask] - rec[mask]) ** 2))
            print(corpus, name, "amplified" if amp else "normal",
                  f"emb={emb:.2f}dB restore={before:.2f}->{after:.2f}dB")
    (dst / "sample_id.txt").write_text(f"{sample_id}\namplification_gain={gain:.3f}\n", encoding="utf-8")


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for corpus, sample_id in SAMPLES.items():
        build(corpus, sample_id)
    (OUT / "听音说明.txt").write_text(
        "01 原始；02 贴近论文；03 最强恢复；04 平衡型；\n"
        "05 对应02-04的篡改（1.5-2.7秒连续静音）；06 对应修复；\n"
        "07 原始放大；08 放大后02-04；09 放大后的篡改与修复。\n"
        "篡改区间统一为 1.5-2.7 秒，便于对比听感。\n",
        encoding="utf-8",
    )
    print("OUT", OUT)


if __name__ == "__main__":
    main()
