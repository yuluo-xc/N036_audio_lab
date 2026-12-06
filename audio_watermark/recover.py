"""Group-wise recovery (paper Section 4.3, p.17736-17738).

For a group with ``z`` damaged frames and ``m - z`` intact frames, the
receiver keeps the reference values carried by the intact frames:

    r'(alpha) = A^(E) v,   split as   r' = A^(E,R) v_R + A^(E,T) v_T

so the compressed vector of the damaged part is obtained from

    S = r' - A^(E,R) v_R  ~=  A^(E,T) v_T

and the damaged frames are rebuilt by IDCT after solving this system.

The paper does not say which solver Eq. (13) uses (assumption A-03), so both
least squares and OMP are exposed through ``Config.recovery_solver``.
"""

from __future__ import annotations

import numpy as np
from scipy.fft import dct, idct

from .config import Config
from .cs import measurement_matrix, solve_unknowns
from .detect import GroupDetection
from .quantize import adaptive_q, dequantize
from .transform import dct_group, idct_frame

_NO_RECOVERY = {
    "recovered": False,
    "reason": "",
    "n_tampered": 0,
    "n_valid_refs": 0,
    "n_unknown": 0,
}


def _restore_with_neighbour_highband(
    group: np.ndarray,
    intact: list[int],
    v_new: np.ndarray,
    j: int,
    cfg: Config,
) -> np.ndarray:
    """Keep the CS-recovered low DCT bands and interpolate the discarded ones.

    The paper's DCT compression keeps only M coefficients, so a plain IDCT
    rebuilds a low-pass frame; the missing high bands are what makes the
    recovered speech sound muffled and chirpy.  Neighbouring intact frames
    give a blind estimate of those bands.  Their scale is matched to the
    recovered low bands, which also corrects the usual amplitude drop.
    """
    M = cfg.dct_keep
    full = np.zeros(cfg.frame_len, dtype=float)
    low = v_new[j * M : (j + 1) * M]
    full[:M] = low

    neighbour_dcts = [dct(group[i], type=2, norm="ortho") for i in intact]
    before = [i for i in intact if i < j]
    after = [i for i in intact if i > j]
    if not before and not after:
        return idct_frame(low, cfg)

    def pick(candidates):
        return max(candidates) if candidates else min(intact)

    i0, i1 = pick(before), pick(after)
    c0 = dct(group[i0], type=2, norm="ortho") if before else neighbour_dcts[0]
    c1 = dct(group[i1], type=2, norm="ortho") if after else neighbour_dcts[-1]
    if i0 == i1:
        estimate = c0
    else:
        w = (j - i0) / (i1 - i0)
        estimate = (1 - w) * c0 + w * c1

    gate = cfg.recovery_highband_gate
    if gate > 0:
        # DCT coefficient k maps to roughly k*sr/(2*frame_len) Hz.  Suppress
        # bands whose neighbour energy is negligible next to the low band;
        # otherwise we inject hiss into parts of the signal that had none.
        low_energy = float(np.sum(estimate[:M] ** 2))
        bin_hz = cfg.sr / (2 * cfg.frame_len)
        edges = [M,
                 min(int(2760 / bin_hz), cfg.frame_len),
                 min(int(5500 / bin_hz), cfg.frame_len),
                 cfg.frame_len]
        for a, b in zip(edges[:-1], edges[1:]):
            if b <= a:
                continue
            if float(np.sum(estimate[a:b] ** 2)) < gate * low_energy:
                estimate[a:b] = 0.0

    low_ref = np.asarray(estimate[:M], dtype=float)
    ref_norm = float(np.linalg.norm(low_ref))
    blend = cfg.recovery_neighbor_blend
    if blend > 0:
        low = (1 - blend) * low + blend * low_ref
        full[:M] = low
    if ref_norm > 1e-12:
        scale = min(float(np.linalg.norm(low)) / ref_norm, 3.0)
        full[M:] = estimate[M:] * scale
    return idct(full, type=2, norm="ortho")


def _neighbour_prior(group: np.ndarray, intact: list[int], tampered: list[int],
                     group_id: int, n_frames: int, cfg: Config) -> np.ndarray:
    """DCT low-band prior from the chronologically nearest intact frame."""
    from .framing import frame_order

    order = frame_order(n_frames, cfg)
    m = cfg.frames_per_group
    chrono = {j: int(order[group_id * m + j]) for j in range(m)}
    prior = []
    for j in tampered:
        nearest = min(intact, key=lambda i: abs(chrono[i] - chrono[j]))
        prior.append(dct(group[nearest], type=2, norm="ortho")[: cfg.dct_keep])
    return np.concatenate(prior)


def recover_group(
    group: np.ndarray,
    detection: GroupDetection,
    cfg: Config,
    group_id: int,
    force: bool = False,
    n_frames: int | None = None,
) -> tuple[np.ndarray, dict]:
    """Recover one group.

    ``force=True`` ignores the speech threshold and tries to recover whenever
    at least one frame is flagged; this is used by the bonus experiment that
    studies the ``delta = 3`` blind spot.
    """
    group = np.asarray(group, dtype=float)
    tampered = list(detection.tampered_frames)
    m = cfg.frames_per_group
    M = cfg.dct_keep

    if not tampered:
        return group.copy(), {**_NO_RECOVERY, "reason": "no tampered frame"}
    if not detection.group_tampered and not force:
        return group.copy(), {
            **_NO_RECOVERY,
            "reason": "group below speech threshold",
            "n_tampered": len(tampered),
        }
    if len(tampered) == m:
        return group.copy(), {
            **_NO_RECOVERY,
            "reason": "all frames damaged; no reference value left",
            "n_tampered": len(tampered),
        }

    intact = [j for j in range(m) if j not in tampered]
    v_received = dct_group(group, cfg)

    known_idx = np.concatenate(
        [np.arange(j * M, (j + 1) * M, dtype=int) for j in intact]
    )
    unknown_idx = np.concatenate(
        [np.arange(j * M, (j + 1) * M, dtype=int) for j in tampered]
    )

    # Reference rows are frame-major: frame j owns rows j*rpf ... (j+1)*rpf-1.
    rpf = cfg.refs_per_frame
    valid_rows = np.concatenate(
        [np.arange(j * rpf, (j + 1) * rpf, dtype=int) for j in intact]
    )
    r_valid = np.concatenate(
        [dequantize(detection.frames[j].reference_levels, cfg, adaptive_q(group, cfg)) for j in intact]
    )

    a = measurement_matrix(cfg.refs_per_group, m * M, cfg.seed, cfg.orthonormal_measurements)
    a_e = a[valid_rows]
    rhs = r_valid - a_e[:, known_idx] @ v_received[known_idx]
    a_t = a_e[:, unknown_idx]
    underdetermined = valid_rows.size < unknown_idx.size
    solver = cfg.recovery_solver
    if cfg.adaptive_solver and not underdetermined and solver in ("lstsq", "lasso"):
        # Overdetermined systems benefit from regularisation (measured:
        # lstsq 397% vs ridge 92% / omp 84% relative error).  Underdetermined
        # systems see no benefit, so keep the configured default there.
        solver = "ridge"
    noise_floor = (cfg.q / cfg.r_max) / np.sqrt(12.0) if solver == "lasso" else 0.0
    if cfg.solve_prior_weight > 0 and n_frames is not None:
        # Tikhonov-style prior terms are added inside the solve, not applied
        # after reconstruction.  The prior comes from the chronologically
        # nearest intact frame, which is important under permuted grouping.
        prior = _neighbour_prior(group, intact, tampered, group_id, n_frames, cfg)
        rhs_scale = float(np.linalg.norm(rhs)) / max(np.sqrt(rhs.size), 1)
        prior_scale = float(np.linalg.norm(prior)) / max(np.sqrt(prior.size), 1)
        lam = cfg.solve_prior_weight * rhs_scale / max(prior_scale, 1e-12)
        a_t = np.vstack([a_t, lam * np.eye(a_t.shape[1])])
        rhs = np.concatenate([rhs, lam * prior])
        solver = "lstsq"
        noise_floor = 0.0
    v_unknown = solve_unknowns(
        a_t, rhs, solver=solver, sparsity=cfg.omp_sparsity,
        ridge_lambda=cfg.ridge_lambda, noise_floor=noise_floor,
    )
    if not np.isfinite(v_unknown).all():
        return group.copy(), {**_NO_RECOVERY, "reason": "non-finite solution", "n_tampered": len(tampered)}

    v_new = v_received.copy()
    v_new[unknown_idx] = v_unknown

    out = group.copy()
    for j in tampered:
        if cfg.recovery_postprocess:
            out[j] = _restore_with_neighbour_highband(group, intact, v_new, j, cfg)
        else:
            out[j] = idct_frame(v_new[j * M : (j + 1) * M], cfg)

    return out, {
        "recovered": True,
        "reason": "estimate produced; quality requires evaluation",
        "solver": solver,
        "underdetermined": bool(underdetermined),
        "relative_residual": float(np.linalg.norm(a_t @ v_unknown - rhs) / max(np.linalg.norm(rhs), 1e-12)),
        "n_tampered": len(tampered),
        "n_valid_refs": int(valid_rows.size),
        "n_unknown": int(unknown_idx.size),
    }


def detect_and_recover(
    x: np.ndarray, cfg: Config, force: bool = False, trim: bool = False
) -> tuple[np.ndarray, list[GroupDetection], list[dict]]:
    """Detect tampering and rebuild the damaged frames of a whole signal.

    The output keeps the zero padding of the last group (``trim=False``) so
    that it is byte-for-byte the same grid the embedder used.
    """
    from .detect import detect_signal
    from .framing import chronological_flags, merge_groups, pad_signal, split_groups

    x = np.asarray(x, dtype=float)
    padded, n_groups, pad = pad_signal(x, cfg)
    groups = split_groups(padded, cfg)
    detections, _ = detect_signal(x, cfg)

    out = np.empty_like(groups)
    statuses: list[dict] = []
    for gid in range(n_groups):
        out[gid], status = recover_group(
            groups[gid], detections[gid], cfg, gid, force=force,
            n_frames=n_groups * cfg.frames_per_group
        )
        statuses.append(status)

    y = merge_groups(out, cfg)

    strength = cfg.recovery_temporal_smooth
    if strength > 0:
        # Logical frames are permuted inside a group, so smooth in chronological
        # order after merging.  Averaging three neighbouring CS estimates
        # reduces the frame-to-frame coefficient jitter heard as "gurgling".
        flags = chronological_flags(detections, cfg)
        if flags.any():
            frames = y.reshape(-1, cfg.frame_len).copy()
            coeffs = np.array([dct(f, type=2, norm="ortho") for f in frames])
            M = cfg.dct_keep
            for i in np.flatnonzero(flags):
                lo, hi = max(0, i - 1), min(len(frames), i + 2)
                weights = np.array([0.25, 0.5, 0.25])[: hi - lo]
                weights = weights / weights.sum()
                avg = np.sum(coeffs[lo:hi] * weights[:, None], axis=0)
                coeffs[i, :M] = (1 - strength) * coeffs[i, :M] + strength * avg[:M]
                full = np.zeros(cfg.frame_len, dtype=float)
                full[:M] = coeffs[i, :M]
                frames[i] = idct(full, type=2, norm="ortho")
            y = frames.ravel()

    if cfg.bwe_fold:
        # Very cheap SBR-like surrogate: mirror the solved low-band DCT into
        # the discarded high band at low level.  Evaluation-only candidate.
        flags = chronological_flags(detections, cfg)
        frames = y.reshape(-1, cfg.frame_len).copy()
        M = cfg.dct_keep
        for i in np.flatnonzero(flags):
            coeff = dct(frames[i], type=2, norm="ortho")
            high = np.resize(coeff[:M][::-1], cfg.frame_len - M) * 0.25
            coeff[M:] = high
            frames[i] = idct(coeff, type=2, norm="ortho")
        y = frames.ravel()

    declick_ms = cfg.recovery_declick_ms
    if declick_ms > 0:
        # Rectangular-frame reconstruction leaves a sample-step at every
        # 20 ms boundary.  Spread that step over a short raised-cosine ramp.
        flags = chronological_flags(detections, cfg)
        frames = y.reshape(-1, cfg.frame_len).copy()
        width = max(1, min(int(round(cfg.sr * declick_ms / 1000)), cfg.frame_len // 2))
        ramp = np.linspace(0, 1, width, endpoint=False)
        for i in np.flatnonzero(flags):
            if i > 0:
                jump = frames[i, 0] - frames[i - 1, -1]
                frames[i, :width] -= jump * (1 - ramp)
            if i + 1 < len(frames):
                jump = frames[i + 1, 0] - frames[i, -1]
                frames[i, -width:] += jump * ramp[::-1]
        y = frames.ravel()

    if trim and pad:
        y = y[: x.size]
    return y, detections, statuses
