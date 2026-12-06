"""DWT / DCT transforms and coefficient-domain bit embedding.

Paper mapping
-------------
* 2-level DWT per frame (p.17735).
* Reference values -> detail ("high frequency") coefficients with the
  largest energy, one value per selected coefficient (p.17734-17735).
* Location data / sync code -> LL ("approximate component") coefficients
  with the largest energy (p.17735).

Implementation note (A-04)
--------------------------
The paper does not specify a reversible coefficient-level embedding rule.
We choose dither-modulation QIM as implementation assumption A-04:
bit 0 -> lattice k*alpha; bit 1 -> lattice k*alpha + alpha/2.
This is not an assertion that the authors used QIM. Its robustness must be
measured; supporting blind extraction alone does not establish semi-fragility.
"""

from __future__ import annotations

import numpy as np
import pywt
from scipy.fft import dct, idct

from .config import Config


# ----------------------------------------------------------------------
# DWT
# ----------------------------------------------------------------------
def dwt_forward(frame: np.ndarray, cfg: Config) -> list[np.ndarray]:
    """2-level DWT of one frame. The frame is zero-padded to a length that is
    a multiple of ``2**dwt_level`` so that ``dwt_inverse`` is length-exact."""
    x = np.asarray(frame, dtype=float).ravel()
    pad = (-x.size) % (1 << cfg.dwt_level)
    if pad:
        x = np.pad(x, (0, pad))
    return pywt.wavedec(
        x, cfg.dwt_wavelet, level=cfg.dwt_level, mode=cfg.dwt_mode
    )


def dwt_inverse(coeffs: list[np.ndarray], cfg: Config, target_len: int) -> np.ndarray:
    """Inverse DWT, trimmed back to ``target_len`` samples."""
    rec = np.asarray(
        pywt.waverec(coeffs, cfg.dwt_wavelet, mode=cfg.dwt_mode), dtype=float
    )
    padded_len = target_len + (-target_len) % (1 << cfg.dwt_level)
    return rec[:padded_len][:target_len]


def alpha_scale(x: np.ndarray, cfg: Config) -> float:
    """Blind RMS-based scale for the QIM step.

    Both embedder and receiver compute it from the signal they hold, so no
    side information is needed.  Rounding to one decimal keeps the two
    estimates identical despite the (small) watermark perturbation.
    """
    if not cfg.alpha_normalize:
        return 1.0
    # Median frame RMS is robust to tampering that zeros fewer than half of
    # the frames; a whole-signal RMS would shift and desynchronise QIM.
    from .framing import pad_signal, split_groups

    values = np.asarray(x, dtype=float).ravel()
    if values.size == 0 or not np.isfinite(values).all():
        raise ValueError("alpha_scale needs a finite non-empty signal")
    padded, _, _ = pad_signal(values, cfg)
    frames = split_groups(padded, cfg).reshape(-1, cfg.frame_len)
    rms = np.sqrt(np.mean(frames ** 2, axis=1))
    peak = float(np.max(rms))
    if peak <= 0:
        return 1.0
    # Exclude fully zeroed frames (tampering) before taking the median.
    live = rms[rms > 1e-3 * peak]
    if live.size == 0:
        return 1.0
    raw = float(np.median(live)) / cfg.alpha_target_rms
    # Half steps stay stable even when 40% of frames are removed by tampering.
    return float(np.clip(round(raw * 2) / 2, 0.5, 4.0))


def detail_band_ids(coeffs: list[np.ndarray]) -> list[int]:
    """Indices of the detail sub-bands in a ``pywt.wavedec`` list."""
    return list(range(1, len(coeffs)))


# ----------------------------------------------------------------------
# DCT (the "compressed" representation)
# ----------------------------------------------------------------------
def dct_frame(frame: np.ndarray, cfg: Config) -> np.ndarray:
    """DCT-II of one frame, truncated to the M low-frequency coefficients."""
    coeffs = dct(np.asarray(frame, dtype=float).ravel(), type=2, norm="ortho")
    return coeffs[: cfg.dct_keep]


def idct_frame(kept: np.ndarray, cfg: Config) -> np.ndarray:
    """Zero-pad the kept DCT coefficients and invert."""
    full = np.zeros(cfg.frame_len, dtype=float)
    kept = np.asarray(kept, dtype=float).ravel()
    full[: kept.size] = kept
    return idct(full, type=2, norm="ortho")


def dct_group(group: np.ndarray, cfg: Config) -> np.ndarray:
    """Concatenate the truncated DCT vectors of all frames in a group (v)."""
    return np.concatenate([dct_frame(f, cfg) for f in group])


# ----------------------------------------------------------------------
# Coefficient selection and QIM
# ----------------------------------------------------------------------
def top_energy_indices(
    coeffs: list[np.ndarray], band_ids: list[int], count: int
) -> list[tuple[int, int]]:
    """Return ``count`` (band, position) pairs with the largest |coefficient|.

    Ties are broken by ``(band, position)`` so that embedding and extraction
    pick the same indices.
    """
    entries: list[tuple[float, int, int]] = []
    for b in band_ids:
        arr = np.asarray(coeffs[b])
        for i in range(arr.size):
            entries.append((abs(float(arr[i])), b, i))
    if count > len(entries):
        raise ValueError(
            f"not enough coefficients: requested {count}, available {len(entries)}"
        )
    entries.sort(key=lambda e: (-e[0], e[1], e[2]))
    return [(b, i) for _, b, i in entries[:count]]


def keyed_indices(
    coeffs: list[np.ndarray],
    band_ids: list[int],
    count: int,
    key: tuple[int, ...],
) -> list[tuple[int, int]]:
    """Stable, seed-derived coefficient positions (assumption A-04b).

    The paper uses the largest-energy coefficients, but QIM moves them by up
    to ``alpha/2`` and can swap near-tied ranks, so embedding and blind
    extraction may select different positions.  A keyed selection is
    independent of the signal and therefore reproducible at the receiver.
    """
    sizes = [int(np.asarray(coeffs[b]).size) for b in band_ids]
    total = sum(sizes)
    if count > total:
        raise ValueError(
            f"not enough coefficients: requested {count}, available {total}"
        )
    rng = np.random.default_rng(key)
    chosen = rng.choice(total, size=count, replace=False)
    offsets = np.concatenate([[0], np.cumsum(sizes)])
    out: list[tuple[int, int]] = []
    for flat in chosen:
        band_pos = int(np.searchsorted(offsets, int(flat), side="right") - 1)
        out.append((band_ids[band_pos], int(flat) - int(offsets[band_pos])))
    return out


def select_indices(
    coeffs: list[np.ndarray],
    band_ids: list[int],
    count: int,
    index_mode: str = "energy",
    index_key: tuple[int, ...] | None = None,
) -> list[tuple[int, int]]:
    if index_mode == "energy":
        return top_energy_indices(coeffs, band_ids, count)
    if index_mode == "keyed":
        if index_key is None:
            raise ValueError("keyed index selection requires index_key")
        return keyed_indices(coeffs, band_ids, count, index_key)
    raise ValueError(f"unknown index_mode: {index_mode}")


def qim_embed(value: float, bit: int, alpha: float) -> float:
    """Quantization index modulation with step ``alpha`` and dither ``alpha/2``."""
    dither = 0.0 if int(bit) == 0 else 0.5 * alpha
    return float(np.round((float(value) - dither) / alpha) * alpha + dither)


def qim_extract(value: float, alpha: float) -> int:
    """Nearest-lattice bit decision (blind)."""
    d0, d1 = 0.0, 0.5 * alpha
    r0 = np.round((float(value) - d0) / alpha) * alpha + d0
    r1 = np.round((float(value) - d1) / alpha) * alpha + d1
    return 0 if abs(float(value) - r0) <= abs(float(value) - r1) else 1


def embed_bits_in_bands(
    coeffs: list[np.ndarray],
    band_ids: list[int],
    bits: np.ndarray,
    alpha: float,
    index_mode: str = "energy",
    index_key: tuple[int, ...] | None = None,
) -> list[tuple[int, int]]:
    """Embed one bit per selected coefficient; returns the used indices."""
    bits = np.asarray(bits, dtype=np.uint8).ravel()
    indices = select_indices(coeffs, band_ids, bits.size, index_mode, index_key)
    for (b, i), bit in zip(indices, bits):
        coeffs[b][i] = qim_embed(coeffs[b][i], int(bit), alpha)
    return indices


def qim_embed_rank_preserving(
    value: float, bit: int, alpha: float, threshold: float
) -> float:
    """QIM embedding that keeps ``|value|`` above a rank threshold.

    The paper selects the largest-energy coefficients for embedding, but plain
    QIM can move a selected coefficient below the (N+1)-th largest energy and
    thereby change the ranking, so the receiver picks different positions.
    This variant searches nearby lattice points and picks the closest one that
    remains above ``threshold`` (energy of the first unselected coefficient).
    """
    dither = 0.0 if int(bit) == 0 else 0.5 * alpha
    k0 = int(np.round((float(value) - dither) / alpha))
    best = None
    for k in (k0, k0 - 1, k0 + 1, k0 - 2, k0 + 2):
        candidate = k * alpha + dither
        if abs(candidate) >= threshold:
            if best is None or abs(candidate - value) < abs(best - value):
                best = candidate
    if best is None:
        # No nearby lattice point preserves the rank; fall back to nearest.
        best = k0 * alpha + dither
    return float(best)


def embed_bits_rank_preserving(
    coeffs: list[np.ndarray],
    band_ids: list[int],
    bits: np.ndarray,
    alpha: float,
) -> list[tuple[int, int]]:
    """Embed bits into top-energy coefficients, preserving the energy ranking."""
    bits = np.asarray(bits, dtype=np.uint8).ravel()
    indices = top_energy_indices(coeffs, band_ids, bits.size)
    # Threshold = energy of the first coefficient NOT selected.
    entries = []
    for b in band_ids:
        arr = np.asarray(coeffs[b])
        entries.extend(abs(float(arr[i])) for i in range(arr.size))
    entries.sort(reverse=True)
    threshold = entries[bits.size] if len(entries) > bits.size else 0.0
    for (b, i), bit in zip(indices, bits):
        coeffs[b][i] = qim_embed_rank_preserving(
            float(coeffs[b][i]), int(bit), alpha, threshold
        )
    return indices


def extract_bits_from_bands(
    coeffs: list[np.ndarray],
    band_ids: list[int],
    count: int,
    alpha: float,
    index_mode: str = "energy",
    index_key: tuple[int, ...] | None = None,
) -> np.ndarray:
    """Extract ``count`` bits from the selected coefficients (blind)."""
    indices = select_indices(coeffs, band_ids, count, index_mode, index_key)
    return np.array(
        [qim_extract(coeffs[b][i], alpha) for b, i in indices], dtype=np.uint8
    )
