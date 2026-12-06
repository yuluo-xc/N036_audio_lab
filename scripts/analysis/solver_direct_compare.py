"""Fast, equation-level solver comparison on real speech (no audio I/O per case).

For each sample/group we build the exact same recovery system as recover.py,
solve it with every exposed solver, and score the recovered frames against the
untouched original frames.  Complements the slower end-to-end suite.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from audio_watermark.config import Config
from audio_watermark.cs import measurement_matrix, solve_unknowns
from audio_watermark.embed import embed_signal
from audio_watermark.framing import pad_signal, split_groups
from audio_watermark.io import load_json, read_audio
from audio_watermark.pipeline import preset
from audio_watermark.quantize import dequantize
from audio_watermark.transform import dct_group, idct_frame

MANIFEST = ROOT / "data/prepared_dev/manifest.json"
N_SAMPLES = 6
N_GROUPS = 4
DAMAGE = (1, 2, 4)
SOLVERS = ("lstsq", "ridge", "omp", "lasso", "adaptive")


def snr_db(ref: np.ndarray, est: np.ndarray) -> float:
    noise = est - ref
    num = float(np.sum(ref ** 2))
    den = float(np.sum(noise ** 2))
    return float("inf") if den == 0 else 10.0 * np.log10(num / den)


def main() -> None:
    cfg = preset("paper_faithful")
    doc = load_json(MANIFEST)
    rows = doc["rows"][:N_SAMPLES]
    out_rows = []
    for row in rows:
        path = MANIFEST.parent / row["path"]
        x, _, _ = read_audio(path, target_sr=cfg.sr)
        clean, n_groups, _ = pad_signal(x, cfg)
        watermarked, info = embed_signal(x, cfg)
        clean_groups = split_groups(clean, cfg)
        wm_groups = split_groups(watermarked, cfg)
        energies = [float(np.sum(g ** 2)) for g in clean_groups]
        gids = sorted(range(n_groups), key=lambda i: -energies[i])[:N_GROUPS]

        for gid in gids:
            M = cfg.dct_keep
            m = cfg.frames_per_group
            v_true = dct_group(clean_groups[gid], cfg)
            levels = info["reference_levels"][gid]
            a = measurement_matrix(cfg.refs_per_group, m * M, cfg.seed)
            for z in DAMAGE:
                tampered = list(range(z))
                intact = [j for j in range(m) if j not in tampered]
                unknown = np.concatenate(
                    [np.arange(j * M, (j + 1) * M) for j in tampered]
                ).astype(int)
                known = np.concatenate(
                    [np.arange(j * M, (j + 1) * M) for j in intact]
                ).astype(int)
                damaged = wm_groups[gid].copy()
                for j in tampered:
                    damaged[j] = 0.0
                v_received = dct_group(damaged, cfg)
                rpf = cfg.refs_per_frame
                valid_rows = np.concatenate(
                    [np.arange(j * rpf, (j + 1) * rpf) for j in intact]
                ).astype(int)
                r_valid = dequantize(levels[valid_rows], cfg)
                rhs = r_valid - a[valid_rows][:, known] @ v_received[known]
                a_t = a[valid_rows][:, unknown]

                for solver in SOLVERS:
                    actual = "ridge" if solver == "adaptive" and z == 1 else solver
                    if actual == "adaptive":
                        actual = "lstsq"
                    noise_floor = (cfg.q / cfg.r_max) / np.sqrt(12.0) if actual == "lasso" else 0.0
                    v_hat = solve_unknowns(
                        a_t, rhs, solver=actual, sparsity=cfg.omp_sparsity,
                        ridge_lambda=cfg.ridge_lambda, noise_floor=noise_floor,
                    )
                    ref = v_true[unknown]
                    rel_err = float(np.linalg.norm(v_hat - ref) / np.linalg.norm(ref))
                    v_new = v_received.copy()
                    v_new[unknown] = v_hat
                    rec = np.concatenate(
                        [idct_frame(v_new[j * M:(j + 1) * M], cfg) for j in tampered]
                    )
                    orig = np.concatenate([clean_groups[gid][j] for j in tampered])
                    attacked = np.concatenate([damaged[j] for j in tampered])
                    out_rows.append({
                        "sample": row["id"][:8], "group": gid, "damaged_frames": z,
                        "regime": "overdetermined" if z == 1 else "underdetermined",
                        "solver": solver, "actual_solver": actual,
                        "relative_error": rel_err,
                        "recovered_frame_snr_db": snr_db(orig, rec),
                        "attacked_frame_snr_db": snr_db(orig, attacked),
                        "frame_gain_db": snr_db(orig, rec) - snr_db(orig, attacked),
                    })

    dest = ROOT / "work/solver_direct_metrics.csv"
    with dest.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(out_rows[0]))
        writer.writeheader()
        writer.writerows(out_rows)
    print(f"wrote {len(out_rows)} rows -> {dest}")

    for z in DAMAGE:
        regime = "overdetermined" if z == 1 else "underdetermined"
        print(f"\n=== {z} frame(s) damaged, {regime} ===")
        for solver in SOLVERS:
            items = [r for r in out_rows if r["damaged_frames"] == z and r["solver"] == solver]
            err = np.array([r["relative_error"] for r in items])
            gain = np.array([r["frame_gain_db"] for r in items])
            print(f"{solver:10s} rel_err median={np.median(err):8.3f} mean={np.mean(err):8.3f} | "
                  f"gain median={np.median(gain):+7.3f} dB mean={np.mean(gain):+7.3f} dB")


if __name__ == "__main__":
    main()
