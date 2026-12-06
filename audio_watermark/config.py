"""Versioned configuration. Unreported paper choices are documented in ASSUMPTIONS.md."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
import hashlib
import json
import math
from pathlib import Path

import pywt


@dataclass(frozen=True)
class Config:
    sr: int = 44100
    frame_ms: float = 20.0
    frame_len_override: int | None = 884  # A-09: engineering grid, not the paper's 882
    frames_per_group: int = 10
    dwt_level: int = 2
    alpha: float = 0.01
    tamper_threshold: int = 3
    sync_code: tuple[int, ...] = (0, 0, 1, 1, 0, 1, 1)
    refs_per_group: int = 100
    dct_keep_ratio: float = 0.1
    bits_per_ref: int = 8
    q: float = 2.5
    r_max: int = 128
    dwt_wavelet: str = "db4"
    dwt_mode: str = "periodization"
    group_id_bits: int = 16
    index_mode: str = "keyed"
    grouping: str = "contiguous"  # shipped presets explicitly use permuted
    seed: int = 20221017
    recovery_solver: str = "lstsq"
    omp_sparsity: int | None = None
    ridge_lambda: float = 0.01
    adaptive_solver: bool = False  # when overdetermined, use ridge/omp; keep lstsq when underdetermined
    detect_code_bits: int = 7  # length of the dynamic detection code; 7 keeps the paper's fixed sync code
    dynamic_detect_code: bool = False  # PRNG-derived detection code in LL instead of fixed sync code
    detect_tolerance: int = 0  # allowed mismatched bits in the detection code (0 = exact match)
    code_primary: bool = False  # when True: intact detection code suppresses XOR-based benign-processing flags
    split_payload: bool = False  # detection code in deepest LL, W+L together in detail bands
    alpha_normalize: bool = False  # scale QIM step by signal RMS (blind, recomputed at receiver)
    alpha_target_rms: float = 0.05  # RMS that maps to alpha scale 1.0
    recovery_postprocess: bool = False  # interpolate high DCT bands from intact frames
    recovery_neighbor_blend: float = 0.0  # weight of neighbour low-band estimate in postprocess
    recovery_highband_gate: float = 0.0  # skip injected bands below this fraction of neighbour low-band energy
    recovery_temporal_smooth: float = 0.0  # temporal low-band DCT smoothing on recovered frames
    recovery_declick_ms: float = 0.0  # cosine ramp length at recovered frame boundaries
    orthonormal_measurements: bool = False  # QR-orthonormalise rows of A
    orthogonal_embed: bool = False  # project watermark perturbation off DCT low band
    adaptive_quant: bool = False  # select q from signal level, blindly re-estimated at receiver
    min_flag_run: int = 1  # suppress isolated tamper flags shorter than this many frames
    bwe_fold: bool = False  # rough high-band folding on recovered frames
    codec_gain_compensation: float = 1.0  # receiver-side gain compensation for codec attacks
    codec_gain_search: bool = False  # blindly pick gain from detection-code agreement
    solve_prior_weight: float = 0.0  # Tikhonov weight pulling unknowns to chronological neighbour prior
    schema_version: int = 2

    def __post_init__(self):
        integer_bounds = {
            "sr": (8000, 96000), "frames_per_group": (2, 64),
            "min_flag_run": (1, 32),
            "refs_per_group": (1, 8192), "dwt_level": (1, 5),
            "bits_per_ref": (2, 16), "r_max": (1, 32768),
            "group_id_bits": (1, 24), "seed": (0, 2**32 - 1),
            "tamper_threshold": (0, self.frames_per_group - 1),
            "detect_code_bits": (1, 64), "detect_tolerance": (0, 64),
        }
        for key, (lo, hi) in integer_bounds.items():
            value = getattr(self, key)
            if type(value) is not int or not lo <= value <= hi:
                raise ValueError(f"{key} must be an integer in [{lo}, {hi}]")
        if not 0.01 <= self.alpha_target_rms <= 1.0:
            raise ValueError("alpha_target_rms must be in [0.01, 1.0]")
        if not 0.0 <= self.recovery_neighbor_blend <= 1.0:
            raise ValueError("recovery_neighbor_blend must be in [0.0, 1.0]")
        if not 0.0 <= self.recovery_highband_gate <= 1.0:
            raise ValueError("recovery_highband_gate must be in [0.0, 1.0]")
        if not 0.0 <= self.recovery_temporal_smooth <= 1.0:
            raise ValueError("recovery_temporal_smooth must be in [0.0, 1.0]")
        if not 0.0 <= self.recovery_declick_ms <= 10.0:
            raise ValueError("recovery_declick_ms must be in [0.0, 10.0]")
        if not 0.5 <= self.codec_gain_compensation <= 2.0:
            raise ValueError("codec_gain_compensation must be in [0.5, 2.0]")
        if not 0.0 <= self.solve_prior_weight <= 1.0:
            raise ValueError("solve_prior_weight must be in [0.0, 1.0]")
        for key in ("frame_ms", "alpha", "q", "ridge_lambda", "dct_keep_ratio"):
            value = getattr(self, key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"{key} must be finite and positive")
        if not 1 <= self.frame_ms <= 200 or self.alpha > 1 or self.q > 1000:
            raise ValueError("frame_ms/alpha/q outside safety limits")
        if self.schema_version != 2:
            raise ValueError("unsupported schema_version; use a version 2 configuration")
        if self.frame_len_override is not None and (type(self.frame_len_override) is not int or self.frame_len_override <= 0):
            raise ValueError("frame_len_override must be a positive integer or null")
        if not 16 <= self.frame_len <= 8192:
            raise ValueError("effective frame length must be in [16, 8192]")
        if self.frame_len % (2**self.dwt_level):
            raise ValueError("this coefficient-embedding implementation requires a frame grid divisible by 2**dwt_level; DWT itself supports other lengths")
        if self.refs_per_group % self.frames_per_group:
            raise ValueError("refs_per_group must be divisible by frames_per_group")
        if not 0 < self.dct_keep_ratio <= 1:
            raise ValueError("dct_keep_ratio must be in (0, 1]")
        if 2*self.r_max > 2**self.bits_per_ref:
            raise ValueError("bits_per_ref cannot encode the quantizer range")
        if self.index_mode not in ("keyed", "energy", "energy_rank") or self.grouping not in ("contiguous", "permuted", "strided"):
            raise ValueError("invalid index_mode or grouping")
        if self.recovery_solver not in ("lstsq", "omp", "ridge", "lasso", "irl1"):
            raise ValueError("recovery_solver must be lstsq, omp, ridge, lasso or irl1")
        if self.omp_sparsity is not None and (type(self.omp_sparsity) is not int or self.omp_sparsity <= 0):
            raise ValueError("omp_sparsity must be positive or null")
        if self.dwt_mode not in ("periodization", "symmetric"):
            raise ValueError("unsupported DWT boundary mode")
        object.__setattr__(self, "sync_code", tuple(self.sync_code))
        if not self.sync_code or len(self.sync_code) > 64 or any(type(b) is not int or b not in (0, 1) for b in self.sync_code):
            raise ValueError("sync_code must contain 1..64 binary integers")
        if self.detect_tolerance >= self.detect_code_bits:
            raise ValueError("detect_tolerance must be smaller than detect_code_bits")
        if self.split_payload:
            if not self.dynamic_detect_code:
                raise ValueError("split_payload requires dynamic_detect_code")
            if self.index_mode != "keyed":
                raise ValueError("split_payload requires keyed index selection")
        wavelet = pywt.Wavelet(self.dwt_wavelet)
        if not wavelet.orthogonal or pywt.dwt_max_level(self.frame_len, wavelet.dec_len) < self.dwt_level:
            raise ValueError("choose an orthogonal wavelet and sufficient frame length")
        length = self.frame_len
        details = 0
        for _ in range(self.dwt_level):
            length = pywt.dwt_coeff_len(length, wavelet.dec_len, self.dwt_mode)
            details += length
        detail_payload = 2 * self.ref_bits_per_frame if self.split_payload else self.ref_bits_per_frame
        if self.ll_bits_per_frame > length or detail_payload > details:
            raise ValueError(f"payload exceeds capacity: LL {self.ll_bits_per_frame}/{length}, detail {detail_payload}/{details}")
        if self.refs_per_group * self.frames_per_group * self.dct_keep > 4_000_000:
            raise ValueError("measurement matrix exceeds 4 million elements; reduce k/M/group size")

    @property
    def frame_len(self):
        return self.frame_len_override if self.frame_len_override is not None else int(round(self.sr*self.frame_ms/1000))

    @property
    def refs_per_frame(self):
        return self.refs_per_group // self.frames_per_group

    @property
    def dct_keep(self):
        return max(1, int(round(self.frame_len*self.dct_keep_ratio)))

    @property
    def ref_bits_per_frame(self):
        return self.refs_per_frame * self.bits_per_ref

    @property
    def header_bits(self):
        """Length of the dynamic detection code (or the fixed sync code)."""
        return self.detect_code_bits if self.dynamic_detect_code else len(self.sync_code)

    @property
    def ll_header_bits(self):
        # In dynamic mode the group id is folded into the PRNG-derived code,
        # so no separate 16-bit group-id field is stored (saves capacity).
        return self.header_bits + (0 if self.dynamic_detect_code else self.group_id_bits)

    @property
    def ll_bits_per_frame(self):
        if self.split_payload:
            return self.ll_header_bits
        return self.ll_header_bits + self.ref_bits_per_frame

    def to_dict(self):
        return asdict(self)

    def fingerprint(self):
        return hashlib.sha256(json.dumps(self.to_dict(), sort_keys=True).encode()).hexdigest()

    @classmethod
    def from_dict(cls, value):
        if not isinstance(value, dict):
            raise ValueError("configuration must be a JSON object")
        unknown = set(value) - {f.name for f in fields(cls)}
        if unknown:
            raise ValueError(f"unknown configuration fields: {sorted(unknown)}")
        try:
            return cls(**value)
        except (TypeError, OverflowError) as exc:
            raise ValueError(f"invalid configuration value: {exc}") from exc

    @classmethod
    def load(cls, path):
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8-sig")))
