"""Embedding stage (paper Section 3, p.17732-17735).

Per frame group:
  1. DCT every frame, truncate to ``M`` coefficients, concatenate -> v.
  2. r = A v (Gaussian, row-normalized), quantize to integers.
  3. Per frame j: pack its k/m reference integers into ``W_j`` bits.
     Draw the PRNG stream ``R_j``; location payload ``L_j = W_j XOR R_j``.
  4. DWT the frame; embed W_j in the largest-energy detail coefficients and
     [sync code | group id | L_j] in the largest-energy LL coefficients.
  5. Inverse DWT and regroup.
"""

from __future__ import annotations

import numpy as np
from scipy.fft import dct, idct

from .config import Config
from .cs import measurement_matrix
from .framing import merge_groups, pad_signal, split_groups
from .quantize import adaptive_q, quantize
from .transform import (
    alpha_scale,
    dct_group,
    detail_band_ids,
    dwt_forward,
    dwt_inverse,
    embed_bits_in_bands,
    embed_bits_rank_preserving,
)
from .watermark import (
    dynamic_detect_code, encode_values, ll_payload, location_payload, prng_bits,
)


def embed_group(
    group: np.ndarray, cfg: Config, group_id: int, scale: float = 1.0
) -> tuple[np.ndarray, np.ndarray]:
    """Embed one group.  Returns ``(watermarked_group, quantized_reference_levels)``."""
    group = np.asarray(group, dtype=float)
    step = cfg.alpha * scale
    m = cfg.frames_per_group
    if group.shape != (m, cfg.frame_len):
        raise ValueError(f"group shape must be {(m, cfg.frame_len)}, got {group.shape}")

    # --- reference values for the whole group -------------------------
    v = dct_group(group, cfg)
    a = measurement_matrix(cfg.refs_per_group, v.size, cfg.seed, cfg.orthonormal_measurements)
    levels = quantize(a @ v, cfg, adaptive_q(group, cfg))

    out = np.empty_like(group)
    for j in range(m):
        frame = group[j]

        # --- reference payload W_j and location payload L_j -----------
        frame_levels = levels[
            j * cfg.refs_per_frame : (j + 1) * cfg.refs_per_frame
        ]
        w_bits = encode_values(frame_levels, cfg.bits_per_ref)
        r_bits = prng_bits(cfg.seed, group_id, j, w_bits.size)
        l_bits = location_payload(w_bits, r_bits)

        # --- DWT and embedding ----------------------------------------
        coeffs = dwt_forward(frame, cfg)
        if cfg.split_payload:
            # Detection code goes to the deepest LL; W and L share the detail
            # bands in one disjoint keyed selection.
            embed_bits_in_bands(
                coeffs,
                detail_band_ids(coeffs),
                np.concatenate([w_bits, l_bits]),
                step,
                index_mode=cfg.index_mode,
                index_key=(cfg.seed, group_id, j, 101),
            )
        elif cfg.index_mode == "energy_rank":
            embed_bits_rank_preserving(coeffs, detail_band_ids(coeffs), w_bits, step)
        else:
            embed_bits_in_bands(
                coeffs,
                detail_band_ids(coeffs),
                w_bits,
                step,
                index_mode=cfg.index_mode,
                index_key=(cfg.seed, group_id, j, 101),
            )

        code = (
            dynamic_detect_code(cfg.seed, group_id, j, cfg.detect_code_bits)
            if cfg.dynamic_detect_code
            else np.array(cfg.sync_code, dtype=np.uint8)
        )
        if cfg.split_payload:
            # Only the detection code occupies the deepest LL band.
            header = code
        elif cfg.dynamic_detect_code:
            # The group id is encoded in the detection code itself (it is a
            # PRNG key input), so no separate group-id field is needed.
            header = np.concatenate([code, l_bits])
        else:
            header = np.concatenate([code, ll_payload(group_id, l_bits, cfg.group_id_bits)])
        if cfg.index_mode == "energy_rank":
            embed_bits_rank_preserving(coeffs, [0], header, step)
        else:
            embed_bits_in_bands(
                coeffs,
                [0],
                header,
                step,
                index_mode=cfg.index_mode,
                index_key=(cfg.seed, group_id, j, 202),
            )

        out[j] = dwt_inverse(coeffs, cfg, cfg.frame_len)
        if cfg.orthogonal_embed:
            # Remove the component of the watermark perturbation that lies in
            # the DCT low band used for CS reference values.
            perturb = dct(out[j] - frame, type=2, norm="ortho")
            perturb[: cfg.dct_keep] = 0.0
            out[j] = frame + idct(perturb, type=2, norm="ortho")

    return out, levels


def embed_signal(
    x: np.ndarray, cfg: Config, trim: bool = False
) -> tuple[np.ndarray, dict]:
    """Embed the watermark into a whole signal.

    By default the returned signal is zero-padded to a whole number of frame
    groups.  Trimming it (``trim=True``) removes part of the last frame and
    therefore breaks blind extraction of that frame; keep the padded length
    for a self-contained watermarked file.

    Returns ``(watermarked_signal, info)``.  ``info`` contains the number of
    groups, the padding length and the quantized reference levels (useful for
    unit tests and for the "known side information" ablation).
    """
    x = np.asarray(x, dtype=float)
    padded, n_groups, pad = pad_signal(x, cfg)
    groups = split_groups(padded, cfg)
    if n_groups > (1 << cfg.group_id_bits):
        raise ValueError(
            f"{n_groups} groups do not fit in {cfg.group_id_bits} group-id bits"
        )

    scale = alpha_scale(padded, cfg)
    out = np.empty_like(groups)
    all_levels = np.empty((n_groups, cfg.refs_per_group), dtype=int)
    for gid in range(n_groups):
        out[gid], all_levels[gid] = embed_group(groups[gid], cfg, gid, scale)

    y = merge_groups(out, cfg)
    if trim and pad:
        y = y[: x.size]
    return y, {"n_groups": n_groups, "pad": pad, "reference_levels": all_levels}
