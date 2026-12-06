"""Candidate combination presets to validate after the single-preset screen."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

VARIANTS = [
    {"name": "combo_cs_hifi12_lasso", "preset": "cs_recovery",
     "overrides": {"bits_per_ref": 12, "r_max": 2048, "q": 0.3, "recovery_solver": "lasso"}},
    {"name": "combo_cs_hifi16_lasso", "preset": "cs_recovery",
     "overrides": {"refs_per_group": 120, "bits_per_ref": 16, "r_max": 32768, "q": 0.3, "recovery_solver": "lasso"}},
    {"name": "combo_robust_head_lasso", "preset": "robust_head_primary",
     "overrides": {"recovery_solver": "lasso"}},
]

ATTACKS = [
    {"kind": "none"},
    {"kind": "random_frames", "ratio": 0.2},
    {"kind": "random_frames", "ratio": 0.4},
    {"kind": "mp3", "bitrate": 64},
    {"kind": "resample", "target_sr": 8000},
]


def main() -> None:
    for i, variant in enumerate(VARIANTS, 11):
        spec = {"purpose": "evaluation", "seed": 31, "blas_threads": 1,
                "subtype": "PCM_16", "speech_metrics": False,
                "variants": [variant], "attacks": ATTACKS}
        path = ROOT / f"configs/combo_screen_v{i:02d}.json"
        path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
        print(path.name, variant["name"])


if __name__ == "__main__":
    main()
