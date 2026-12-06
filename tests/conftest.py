import numpy as np
import pytest

from audio_watermark.config import Config


@pytest.fixture
def cfg() -> Config:
    """Small configuration that keeps the tests fast.

    n = 320 samples (8 kHz / 40 ms), m = 5 frames, k = 40 reference values
    (8 per frame, 6-bit levels), M = 16 retained DCT coefficients.  With one
    frame damaged the recovery system is over-determined: 4 intact frames *
    8 refs = 32 equations for 16 unknown coefficients.  The quantizer range
    q = 2.0 / r_max = 32 avoids saturation for unit-amplitude speech and
    gives an embedding SNR around 42-44 dB, in the paper's ballpark.
    """
    return Config(
        sr=8000,
        frame_ms=40.0,
        frame_len_override=None,  # 320 samples, divisible by 2**2
        frames_per_group=5,
        refs_per_group=40,
        dct_keep_ratio=0.05,
        bits_per_ref=6,
        q=2.0,
        r_max=32,
        group_id_bits=4,
        tamper_threshold=0,
        seed=1234,
    )


@pytest.fixture
def signal(cfg: Config) -> np.ndarray:
    rng = np.random.default_rng(7)
    n_groups = 2
    n = cfg.frame_len * cfg.frames_per_group * n_groups
    t = np.arange(n) / cfg.sr
    x = (
        0.30 * np.sin(2 * np.pi * 150.0 * t)
        + 0.10 * np.sin(2 * np.pi * 300.0 * t)
        + 0.005 * rng.standard_normal(n)
    )
    return x
