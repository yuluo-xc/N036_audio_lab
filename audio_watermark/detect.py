"""Tampering detection and frame-level location (paper Section 4.1-4.2).

The detector is blind: it re-selects the largest-energy coefficients from the
received frame, extracts ``W'`` from the detail bands and ``L'`` from the LL
band, and checks

    W' XOR L' XOR R == 0

for every frame, where ``R`` is the PRNG stream regenerated from the seed.
A frame is flagged when the mismatch is non-zero or when the sync code /
group id cannot be recovered.  The group is declared tampered when more than
``delta`` frames are flagged (paper: delta = 3 for speech, p.17736).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .config import Config
from .framing import pad_signal, split_groups
from .transform import (
    alpha_scale,
    detail_band_ids,
    dwt_forward,
    extract_bits_from_bands,
)
from .watermark import decode_values, dynamic_detect_code, prng_bits


@dataclass
class FrameDetection:
    group_id: int
    frame_id: int
    mismatch: int
    sync_ok: bool
    group_id_ok: bool
    reference_levels: np.ndarray
    reference_bits: np.ndarray
    location_bits: np.ndarray
    code_mismatch: int = 0
    code_primary: bool = False

    @property
    def suspect(self) -> bool:
        """XOR changed while the detection code stayed intact (soft signal)."""
        return self.mismatch > 0 and self.sync_ok and self.group_id_ok

    @property
    def tampered(self) -> bool:
        # Default: any inconsistency flags the frame (paper behaviour).
        # code_primary: an intact detection code is authoritative, so XOR-only
        # changes are treated as "suspect" rather than confirmed tampering.
        if not self.code_primary:
            return (self.mismatch > 0) or (not self.sync_ok) or (not self.group_id_ok)
        return (not self.sync_ok) or (not self.group_id_ok)


@dataclass
class GroupDetection:
    group_id: int
    frames: list[FrameDetection]
    tampered_frames: list[int]
    group_tampered: bool

    @property
    def n_tampered_frames(self) -> int:
        return len(self.tampered_frames)


def detect_frame(
    frame: np.ndarray, cfg: Config, group_id: int, frame_id: int, scale: float = 1.0
) -> FrameDetection:
    coeffs = dwt_forward(frame, cfg)
    step = cfg.alpha * scale
    # energy_rank preserves the energy ranking at embedding time, so the
    # receiver can select with the plain "energy" rule and get the same spots.
    extract_mode = "energy" if cfg.index_mode == "energy_rank" else cfg.index_mode

    if cfg.split_payload:
        payload = extract_bits_from_bands(
            coeffs,
            detail_band_ids(coeffs),
            2 * cfg.ref_bits_per_frame,
            step,
            index_mode=extract_mode,
            index_key=(cfg.seed, group_id, frame_id, 101),
        )
        w_bits = payload[: cfg.ref_bits_per_frame]
        l_bits = payload[cfg.ref_bits_per_frame :]
    else:
        w_bits = extract_bits_from_bands(
            coeffs,
            detail_band_ids(coeffs),
            cfg.ref_bits_per_frame,
            step,
            index_mode=extract_mode,
            index_key=(cfg.seed, group_id, frame_id, 101),
        )
    ll_bits = extract_bits_from_bands(
        coeffs,
        [0],
        cfg.ll_bits_per_frame,
        step,
        index_mode=extract_mode,
        index_key=(cfg.seed, group_id, frame_id, 202),
    )

    n_sync = cfg.header_bits
    expected_code = (
        dynamic_detect_code(cfg.seed, group_id, frame_id, cfg.detect_code_bits)
        if cfg.dynamic_detect_code
        else np.array(cfg.sync_code, dtype=np.uint8)
    )
    code_mismatch = int(np.count_nonzero(ll_bits[:n_sync] != expected_code))
    sync_ok = bool(code_mismatch <= cfg.detect_tolerance)
    if cfg.dynamic_detect_code:
        # Group id is folded into the detection code; matching the code with
        # this group's expected PRNG stream validates the group identity.
        group_id_ok = sync_ok
    else:
        gid_bits = ll_bits[n_sync : cfg.ll_header_bits]
        group_id_ok = bool(np.array_equal(gid_bits, _group_id_bits(group_id, cfg)))
    if not cfg.split_payload:
        l_bits = ll_bits[cfg.ll_header_bits : cfg.ll_header_bits + cfg.ref_bits_per_frame]

    r_bits = prng_bits(cfg.seed, group_id, frame_id, cfg.ref_bits_per_frame)
    mismatch = int(np.count_nonzero(w_bits ^ l_bits ^ r_bits))

    return FrameDetection(
        group_id=group_id,
        frame_id=frame_id,
        mismatch=mismatch,
        sync_ok=sync_ok,
        group_id_ok=group_id_ok,
        code_mismatch=code_mismatch,
        code_primary=cfg.code_primary,
        reference_levels=decode_values(w_bits, cfg.bits_per_ref),
        reference_bits=w_bits,
        location_bits=l_bits,
    )


def detect_group(
    group: np.ndarray, cfg: Config, group_id: int, scale: float = 1.0
) -> GroupDetection:
    frames = [
        detect_frame(group[j], cfg, group_id, j, scale)
        for j in range(cfg.frames_per_group)
    ]
    tampered = [f.frame_id for f in frames if f.tampered]
    return GroupDetection(
        group_id=group_id,
        frames=frames,
        tampered_frames=tampered,
        group_tampered=len(tampered) > cfg.tamper_threshold,
    )


def detect_signal(x: np.ndarray, cfg: Config) -> tuple[list[GroupDetection], dict]:
    """Run detection over a whole signal.

    Padding is recomputed exactly as in :func:`embed_signal`, so the group
    grid is identical as long as the signal length is unchanged.
    """
    padded, n_groups, pad = pad_signal(x, cfg)
    scale = alpha_scale(padded, cfg)
    groups = split_groups(padded, cfg)
    detections = [detect_group(groups[gid], cfg, gid, scale) for gid in range(n_groups)]
    return detections, {"n_groups": n_groups, "pad": pad}


def _group_id_bits(group_id: int, cfg: Config) -> np.ndarray:
    # Same helper as the embedder; imported lazily to keep the module graph flat.
    from .watermark import int_to_bits

    return int_to_bits(group_id, cfg.group_id_bits)
