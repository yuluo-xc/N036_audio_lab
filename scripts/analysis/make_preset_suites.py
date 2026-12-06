"""Generate four split suites for a fair preset screen.

Solver-only presets (ridge_recovery / sparse_recovery / adaptive_ridge) are
excluded: they were already compared head-to-head in solver_compare_v3.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

GROUPS = {
    "A": [
        {"name": "paper_faithful", "preset": "paper_faithful"},
        {"name": "lstsq_baseline", "preset": "paper_faithful", "overrides": {"recovery_solver": "lstsq"}},
        {"name": "cs_recovery", "preset": "cs_recovery"},
    ],
    "B": [
        {"name": "energy_ablation", "preset": "energy_ablation"},
        {"name": "energy_rank", "preset": "energy_rank"},
        {"name": "quick_16k", "preset": "quick_16k"},
    ],
    "C": [
        {"name": "high_fidelity12", "preset": "high_fidelity12"},
        {"name": "high_fidelity16", "preset": "high_fidelity16"},
    ],
    "D": [
        {"name": "robust_head", "preset": "robust_head"},
        {"name": "robust_head_primary", "preset": "robust_head_primary"},
    ],
}

ATTACKS = [
    {"kind": "none"},
    {"kind": "random_frames", "ratio": 0.2},
    {"kind": "random_frames", "ratio": 0.4},
    {"kind": "mp3", "bitrate": 64},
    {"kind": "resample", "target_sr": 8000},
]


def main() -> None:
    for letter, variants in GROUPS.items():
        spec = {
            "purpose": "evaluation",
            "seed": 31,
            "blas_threads": 1,
            "subtype": "PCM_16",
            "speech_metrics": False,
            "variants": variants,
            "attacks": ATTACKS,
        }
        path = ROOT / f"configs/preset_screen_{letter}.json"
        path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{path} variants={len(variants)} attacks={len(ATTACKS)}")


if __name__ == "__main__":
    main()
