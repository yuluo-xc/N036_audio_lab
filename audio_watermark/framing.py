"""Non-overlapping framing and reproducible group/time mappings."""
from __future__ import annotations
import numpy as np
from .config import Config


def mono_array(x):
    x = np.asarray(x, dtype=np.float64)
    if x.ndim != 1 or not x.size or not np.isfinite(x).all():
        raise ValueError("audio must be a non-empty finite mono vector")
    return x


def pad_signal(x, cfg: Config):
    x = mono_array(x)
    size = cfg.frame_len * cfg.frames_per_group
    pad = (-x.size) % size
    n_groups = (x.size + pad) // size
    if n_groups > 2**cfg.group_id_bits:
        raise ValueError("audio exceeds group-id capacity; segment it or increase group_id_bits")
    return np.pad(x, (0, pad)), n_groups, pad


def frame_order(n_frames: int, cfg: Config):
    """Grouped slot -> chronological frame; depends only on config and frame count."""
    if cfg.grouping == "permuted":
        return np.random.default_rng((cfg.seed, 303)).permutation(n_frames)
    if cfg.grouping == "strided":
        # Group g owns one frame from each of the m time layers.  A contiguous
        # edit is therefore spread evenly over groups instead of piling up in
        # a few severely underdetermined groups.  The within-layer order is
        # still keyed-random, so the mapping stays unpredictable.
        m = cfg.frames_per_group
        if n_frames % m:
            return np.arange(n_frames)
        n_groups = n_frames // m
        perm = np.random.default_rng((cfg.seed, 304)).permutation(n_groups)
        order = np.empty(n_frames, dtype=int)
        for slot in range(n_frames):
            group_idx, slot_idx = divmod(slot, m)
            order[slot] = slot_idx * n_groups + perm[group_idx]
        return order
    return np.arange(n_frames)


def split_groups(x, cfg: Config):
    x = mono_array(x)
    if x.size % (cfg.frame_len * cfg.frames_per_group):
        raise ValueError("signal length must contain complete frame groups")
    frames = x.reshape(-1, cfg.frame_len)
    return frames[frame_order(len(frames), cfg)].reshape(-1, cfg.frames_per_group, cfg.frame_len)


def merge_groups(groups, cfg: Config | None = None):
    groups = np.asarray(groups, dtype=float)
    if cfg is None:
        return groups.ravel()
    frames = groups.reshape(-1, cfg.frame_len)
    out = np.empty_like(frames)
    out[frame_order(len(frames), cfg)] = frames
    return out.ravel()


def chronological_flags(detections, cfg: Config):
    grouped = np.array([f.tampered for g in detections for f in g.frames], dtype=bool)
    result = np.empty_like(grouped)
    result[frame_order(len(grouped), cfg)] = grouped
    run = cfg.min_flag_run
    if run > 1:
        i = 0
        while i < len(result):
            if not result[i]:
                i += 1
                continue
            j = i
            while j < len(result) and result[j]:
                j += 1
            if j - i < run:
                result[i:j] = False
            i = j
    return result
