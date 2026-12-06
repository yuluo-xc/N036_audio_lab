r"""Compute per-file RMS of the prepared datasets, to back the level-sensitivity claim in the report.

Usage (from the project root, in the project venv):
    python scripts/analysis/verify_rms.py

Data lives outside the release package; this script is evidence-only.
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import numpy as np
import soundfile as sf


def audit(root: str = "data") -> dict:
    out = {}
    for split in ("dev", "test", "cet4"):
        files = sorted(glob.glob(str(Path(root) / f"prepared_{split}" / "audio" / "*.wav")))
        if not files:
            continue
        rms = []
        for f in files:
            x, _ = sf.read(f, dtype="float64", always_2d=True)
            rms.append(float(np.sqrt(np.mean(x[:, 0] ** 2))))
        out[split] = {
            "n": len(rms),
            "mean": round(float(np.mean(rms)), 4),
            "median": round(float(np.median(rms)), 4),
            "min": round(float(np.min(rms)), 4),
            "max": round(float(np.max(rms)), 4),
        }
    return out


if __name__ == "__main__":
    print(json.dumps(audit(), ensure_ascii=False, indent=2))
