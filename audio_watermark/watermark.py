"""Bit packing, PRNG streams and the XOR location payload.

Paper mapping (p.17735)
-----------------------
* The watermark (quantized reference values) and the location data have the
  same length.
* Location data = watermark XOR pseudo-random numbers.  The PRNG is seeded
  once and reproduced at the receiver.
* A 7-bit synchronization code ``0011011`` and the grouping information are
  embedded together with the location data in the LL sub-band.

Assumption A-05: each quantized reference value is packed as a signed
``bits_per_ref``-bit two's-complement integer.
Assumption A-08: the grouping information is a fixed-width group id embedded
once per frame (the paper only says it is embedded in the approximate
component).
"""

from __future__ import annotations

import numpy as np


def int_to_bits(value: int, n_bits: int) -> np.ndarray:
    """Two's-complement bit vector, most significant bit first."""
    value = int(value) & ((1 << n_bits) - 1)
    return np.array(
        [(value >> (n_bits - 1 - i)) & 1 for i in range(n_bits)], dtype=np.uint8
    )


def bits_to_int(bits: np.ndarray) -> int:
    """Inverse of :func:`int_to_bits` (signed)."""
    bits = np.asarray(bits, dtype=np.uint8).ravel()
    value = 0
    for bit in bits:
        value = (value << 1) | int(bit)
    if value >= (1 << (bits.size - 1)):
        value -= 1 << bits.size
    return value


def encode_values(values: np.ndarray, n_bits: int) -> np.ndarray:
    """Pack a vector of integers into a bit vector."""
    values = np.asarray(values).ravel()
    if values.size == 0:
        return np.zeros(0, dtype=np.uint8)
    return np.concatenate([int_to_bits(int(v), n_bits) for v in values])


def decode_values(bits: np.ndarray, n_bits: int) -> np.ndarray:
    """Unpack a bit vector into signed integers."""
    bits = np.asarray(bits, dtype=np.uint8).ravel()
    if bits.size % n_bits != 0:
        raise ValueError("bit vector length is not a multiple of n_bits")
    return np.array(
        [bits_to_int(bits[i : i + n_bits]) for i in range(0, bits.size, n_bits)],
        dtype=int,
    )


def prng_bits(seed: int, group_id: int, frame_id: int, count: int) -> np.ndarray:
    """Deterministic PRNG bit stream for one (group, frame)."""
    rng = np.random.default_rng((int(seed), int(group_id), int(frame_id)))
    return rng.integers(0, 2, size=count, dtype=np.uint8)


def location_payload(ref_bits: np.ndarray, rng_bits: np.ndarray) -> np.ndarray:
    """Location data L = W XOR R (p.17735)."""
    ref_bits = np.asarray(ref_bits, dtype=np.uint8).ravel()
    rng_bits = np.asarray(rng_bits, dtype=np.uint8).ravel()
    if ref_bits.size != rng_bits.size:
        raise ValueError("reference payload and PRNG stream must have equal length")
    return ref_bits ^ rng_bits


def ll_payload(group_id: int, loc_bits: np.ndarray, group_id_bits: int) -> np.ndarray:
    """Header (sync code is prepended by the caller) + group id + location bits."""
    if group_id >= (1 << group_id_bits):
        raise ValueError(f"group_id {group_id} does not fit in {group_id_bits} bits")
    return np.concatenate(
        [int_to_bits(group_id, group_id_bits), np.asarray(loc_bits, dtype=np.uint8)]
    )


def dynamic_detect_code(seed: int, group_id: int, frame_id: int, n_bits: int) -> np.ndarray:
    """PRNG-derived detection code; group_id and frame_id are part of the key.

    Unlike the paper's fixed sync code ``0011011``, this code differs per
    (group, frame) while remaining reproducible at the receiver from the
    seed alone.  It acts as a robust anchor stored in the low-frequency
    sub-band: MP3/resampling corruption of this code is measurable and can be
    tolerated, whereas tampering that shifts or replaces frames breaks it.
    """
    if n_bits < 1:
        raise ValueError("detection code length must be positive")
    return prng_bits(seed, group_id, frame_id, n_bits) ^ prng_bits(
        seed ^ 0x5A5A, group_id, frame_id, n_bits
    )
