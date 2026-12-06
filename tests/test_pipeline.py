import numpy as np
from dataclasses import replace

from audio_watermark.config import Config
from audio_watermark.detect import detect_signal
from audio_watermark.embed import embed_signal
from audio_watermark.metrics import snr
from audio_watermark.recover import detect_and_recover


def _frame_span(cfg: Config, group_id: int, frame_id: int) -> tuple[int, int]:
    start = (group_id * cfg.frames_per_group + frame_id) * cfg.frame_len
    return start, start + cfg.frame_len


def test_embed_detect_clean(cfg, signal):
    y, info = embed_signal(signal, cfg)
    assert y.shape == signal.shape
    assert snr(signal, y) > 20.0

    detections, meta = detect_signal(y, cfg)
    assert meta["n_groups"] == info["n_groups"]

    for det in detections:
        assert det.tampered_frames == []
        assert det.group_tampered is False
        for frame in det.frames:
            assert frame.mismatch == 0
            assert frame.sync_ok is True
            assert frame.group_id_ok is True

    for gid, det in enumerate(detections):
        for fid, frame in enumerate(det.frames):
            expected = info["reference_levels"][gid][
                fid * cfg.refs_per_frame : (fid + 1) * cfg.refs_per_frame
            ]
            assert np.array_equal(frame.reference_levels, expected)


def test_detects_replaced_frame(cfg, signal):
    y, _ = embed_signal(signal, cfg)
    tampered = y.copy()

    group_id, frame_id = 1, 2
    start, stop = _frame_span(cfg, group_id, frame_id)
    rng = np.random.default_rng(99)
    tampered[start:stop] = rng.standard_normal(cfg.frame_len) * np.std(signal)

    detections, _ = detect_signal(tampered, cfg)
    assert detections[0].tampered_frames == []
    assert frame_id in detections[1].tampered_frames
    assert detections[1].group_tampered is True


def test_recovery_improves_damaged_frame(cfg, signal):
    y, _ = embed_signal(signal, cfg)
    tampered = y.copy()

    group_id, frame_id = 1, 2
    start, stop = _frame_span(cfg, group_id, frame_id)
    tampered[start:stop] = 0.0  # silence the frame

    recovered, detections, statuses = detect_and_recover(tampered, cfg)
    assert frame_id in detections[group_id].tampered_frames
    assert statuses[group_id]["recovered"] is True
    assert statuses[group_id]["n_valid_refs"] == 32
    assert statuses[group_id]["n_unknown"] == 16

    # Intact frames must pass through untouched.
    for fid in range(cfg.frames_per_group):
        if fid == frame_id:
            continue
        s, e = _frame_span(cfg, group_id, fid)
        assert np.allclose(recovered[s:e], tampered[s:e], atol=0.0)

    original_frame = signal[start:stop]
    damaged_snr = snr(original_frame, tampered[start:stop])
    recovered_snr = snr(original_frame, recovered[start:stop])
    assert recovered_snr > damaged_snr + 3.0


def test_speech_threshold_blocks_group_recovery(cfg, signal):
    strict = replace(cfg, tamper_threshold=3)
    y, _ = embed_signal(signal, strict)
    tampered = y.copy()
    start, stop = _frame_span(strict, 1, 2)
    tampered[start:stop] = 0.0

    _, detections, statuses = detect_and_recover(tampered, strict)
    assert detections[1].tampered_frames == [2]
    assert detections[1].group_tampered is False
    assert statuses[1]["recovered"] is False
    assert statuses[1]["reason"] == "group below speech threshold"

    # force=True exposes the delta blind spot for the bonus experiment.
    _, _, forced = detect_and_recover(tampered, strict, force=True)
    assert forced[1]["recovered"] is True
