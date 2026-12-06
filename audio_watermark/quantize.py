"""Scalar quantization of the reference values (paper Eq. 5-6, 9-10).

The paper uses a symmetric mid-rise quantizer with ``r_max`` levels per sign
and step ``q / r_max``.  The exact values of ``q`` and ``r_max`` are not
reported (assumption A-06).

Note: Eq. (10) as printed gives ``(t - 0.5) * q / r_max`` for negative
``t``, which is inconsistent with the interval definition in Eq. (9).  We use
the standard reconstruction ``(t + 0.5) * q / r_max`` for all ``t``; the
discrepancy is recorded in the spec table for the author query.
"""

from __future__ import annotations

import numpy as np

from .config import Config


Q_LEVELS = (1.5, 2.5, 3.5, 5.0, 7.0)


def adaptive_q(group: np.ndarray, cfg: Config) -> float:
    """Blindly pick q from the group'sframe level.

    Fully zeroed (tampered) frames are excluded, so the estimate is stable
    under local tampering.  Coarse discrete levels keep embed/receive aligned.
    """
    if not cfg.adaptive_quant:
        return cfg.q
    frames = np.asarray(group, dtype=float).reshape(-1, cfg.frame_len)
    rms = np.sqrt(np.mean(frames ** 2, axis=1))
    peak = float(np.max(rms)) if rms.size else 0.0
    if peak <= 0:
        return cfg.q
    live = rms[rms > 1e-3 * peak]
    if live.size == 0:
        return cfg.q
    ratio = float(np.median(live)) / 0.05
    target = np.clip(cfg.q * ratio, Q_LEVELS[0], Q_LEVELS[-1])
    return float(min(Q_LEVELS, key=lambda q: abs(q - target)))


def quantize(values: np.ndarray, cfg: Config, q: float | None = None) -> np.ndarray:
    """Map real reference values to integers in ``[-r_max, r_max - 1]``."""
    values = np.asarray(values, dtype=float)
    step = (cfg.q if q is None else q) / cfg.r_max
    levels = np.floor(np.clip(values / step, -cfg.r_max, cfg.r_max - 1)).astype(int)
    return levels


def dequantize(levels: np.ndarray, cfg: Config, q: float | None = None) -> np.ndarray:
    """Reconstruction points used by the receiver (Eq. 10)."""
    levels = np.asarray(levels, dtype=float)
    step = (cfg.q if q is None else q) / cfg.r_max
    return (levels + 0.5) * step
