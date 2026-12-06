import numpy as np
import pytest

from audio_watermark.config import Config
from audio_watermark.cs import measurement_matrix, omp
from audio_watermark.framing import merge_groups, pad_signal, split_groups
from audio_watermark.quantize import dequantize, quantize
from audio_watermark.transform import (
    dwt_forward,
    dwt_inverse,
    qim_embed,
    qim_extract,
)


def test_config_rejects_indivisible_refs():
    with pytest.raises(ValueError):
        Config(refs_per_group=11, frames_per_group=10)


def test_framing_roundtrip():
    cfg = Config(sr=8000, frame_ms=20.0, frame_len_override=None, frames_per_group=5,
                 refs_per_group=5, bits_per_ref=2, r_max=2, group_id_bits=4)
    x = np.arange(1000, dtype=float)
    padded, n_groups, pad = pad_signal(x, cfg)
    assert n_groups == 2
    assert pad == 600
    groups = split_groups(padded, cfg)
    assert groups.shape == (2, 5, 160)
    assert np.array_equal(merge_groups(groups)[: x.size], x)


def test_dwt_roundtrip(cfg):
    rng = np.random.default_rng(0)
    frame = rng.standard_normal(cfg.frame_len)
    coeffs = dwt_forward(frame, cfg)
    rec = dwt_inverse(coeffs, cfg, cfg.frame_len)
    assert rec.shape == frame.shape
    assert np.allclose(rec, frame, atol=1e-10)


def test_measurement_matrix_rows_are_unit_norm():
    a = measurement_matrix(k=17, dim=64, seed=3)
    assert a.shape == (17, 64)
    assert np.allclose(np.linalg.norm(a, axis=1), 1.0, atol=1e-12)


def test_quantize_roundtrip_and_saturation(cfg):
    values = np.linspace(-cfg.q, cfg.q, 101)
    levels = quantize(values, cfg)
    assert levels.min() >= -cfg.r_max
    assert levels.max() <= cfg.r_max - 1
    step = cfg.q / cfg.r_max
    assert np.all(np.abs(dequantize(levels, cfg) - values) <= step / 2 + 1e-12)

    saturated = quantize(np.array([-10.0, 10.0]), cfg)
    assert saturated.tolist() == [-cfg.r_max, cfg.r_max - 1]


def test_qim_bit_roundtrip():
    rng = np.random.default_rng(1)
    alpha = 0.01
    values = rng.standard_normal(200) * 0.1
    bits = rng.integers(0, 2, size=200, dtype=np.uint8)
    embedded = np.array([qim_embed(v, b, alpha) for v, b in zip(values, bits)])
    extracted = np.array([qim_extract(v, alpha) for v in embedded], dtype=np.uint8)
    assert np.array_equal(bits, extracted)


def test_omp_recovers_sparse_vector():
    rng = np.random.default_rng(2)
    a = measurement_matrix(k=48, dim=80, seed=2)
    x = np.zeros(80)
    support = [3, 17, 55]
    x[support] = rng.standard_normal(3)
    y = a @ x
    x_hat = omp(a, y, sparsity=3)
    assert np.linalg.norm(x - x_hat) / np.linalg.norm(x) < 1e-6
