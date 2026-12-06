"""File-oriented service shared by CLI, experiments and web API.

Only evaluate_case receives an original signal or an attack mask. The blind
receiver receives the signal and metadata (configuration + lengths), never
embedding-time measurements, coefficients or truth labels.
"""
from __future__ import annotations
from pathlib import Path
import time
import numpy as np
from .config import Config
from .embed import embed_signal
from .detect import detect_signal
from .recover import detect_and_recover
from .framing import frame_order, chronological_flags
from .cs import measurement_matrix
from .transform import dct_group
from .framing import pad_signal, split_groups
from .io import read_audio, write_audio, save_json, load_json, json_ready
from .metrics import (snr, confusion, frame_detection_summary, bit_error_rate,
                      speech_scores, log_spectral_distance, boundary_jump_ratio)
from .attacks import apply_attack


def preset(name="paper_faithful"):
    if name not in ("paper_faithful", "best_recovery", "best_balanced"):
        raise ValueError("unknown preset")
    return Config.load(Path(__file__).with_name("presets") / f"{name}.json")


def fresh_directory(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=False)
    return path


def packet_config(meta):
    if meta.get("format") != "n036-v2": raise ValueError("unsupported metadata format")
    cfg = Config.from_dict(meta["config"])
    if cfg.fingerprint() != meta.get("config_hash"): raise ValueError("metadata configuration fingerprint mismatch")
    original, encoded = meta.get("original_samples"), meta.get("encoded_samples")
    if type(original) is not int or type(encoded) is not int or not 0 < original <= encoded:
        raise ValueError("invalid metadata lengths")
    if encoded % (cfg.frame_len*cfg.frames_per_group): raise ValueError("invalid encoded frame grid")
    if encoded/cfg.sr > 121: raise ValueError("metadata exceeds duration limit")
    return cfg


def detection_report(detections, cfg, original_samples):
    order = frame_order(sum(len(g.frames) for g in detections), cfg)
    records = []
    for i, f in enumerate(f for g in detections for f in g.frames):
        chronological = int(order[i]); start = chronological*cfg.frame_len
        if start >= original_samples: continue
        records.append(dict(frame=chronological, group=f.group_id, slot=f.frame_id,
                            start_seconds=start/cfg.sr, end_seconds=min(start+cfg.frame_len, original_samples)/cfg.sr,
                            tampered=f.tampered, mismatch_bits=f.mismatch,
                            sync_ok=f.sync_ok, group_id_ok=f.group_id_ok))
    records.sort(key=lambda r: r["frame"])
    return {**frame_detection_summary(detections), "frames": records,
            "message": "Frame evidence is not a calibrated probability. Mismatch can mean damage, wrong config, or no valid watermark.",
            "threshold_policy": "frame evidence retained; group threshold controls recovery eligibility"}


def embedding_diagnostics(x, cfg):
    padded, _, _ = pad_signal(x, cfg)
    saturated = 0; total = 0; maximum = 0.
    for group in split_groups(padded, cfg):
        v = dct_group(group, cfg)
        r = measurement_matrix(cfg.refs_per_group, len(v), cfg.seed, cfg.orthonormal_measurements) @ v
        saturated += int(np.count_nonzero((r < -cfg.q) | (r >= cfg.q)))
        total += len(r); maximum = max(maximum, float(np.max(np.abs(r))))
    return {"reference_saturation_fraction": saturated/total, "reference_abs_max": maximum}


def embed_file(source, out, cfg=None, subtype="PCM_16"):
    cfg = cfg or preset(); out = fresh_directory(out)
    x, sr, conversion = read_audio(source, prepare=True, target_sr=cfg.sr)
    write_audio(out/"original.wav", x, sr)
    start = time.perf_counter(); y, info = embed_signal(x, cfg)
    elapsed = time.perf_counter()-start
    storage = write_audio(out/"watermarked.wav", y, sr, subtype)
    stored, _, _ = read_audio(out/"watermarked.wav", target_sr=sr, max_seconds=121)
    meta = {"format": "n036-v2", "config": cfg.to_dict(), "config_hash": cfg.fingerprint(),
            "original_samples": len(x), "encoded_samples": len(stored), "pad_samples": info["pad"],
            "conversion": conversion, "storage": storage,
            "notice": "Research reconstruction with documented assumptions; metadata contains settings, NOT original audio or reference values. Keep seed private if required."}
    save_json(out/"metadata.json", meta)
    detections, _ = detect_signal(stored, cfg)
    report = {"embed_seconds": elapsed, "embedding_snr_db": snr(x, stored[:len(x)]),
              **embedding_diagnostics(x, cfg), "clean_detection": detection_report(detections, cfg, len(x))}
    save_json(out/"embed_report.json", report)
    return json_ready(report)


def blind_codec_gain(x, cfg: Config):
    """Blindly choose a small global gain from detection-code agreement."""
    if not cfg.codec_gain_search:
        return x
    candidates = (1.0, 1.0 / 0.95)
    scored = []
    for gain in candidates:
        det, _ = detect_signal(x * gain, cfg)
        score = sum(f.mismatch for g in det for f in g.frames)
        scored.append((score, gain))
    best = min(scored)[1]
    return x if best == 1.0 else x * best


def receive_file(source, metadata, out, *, recover=False, force=False):
    meta = load_json(metadata) if not isinstance(metadata, dict) else metadata
    cfg = packet_config(meta); out = fresh_directory(out)
    x, _, _ = read_audio(source, target_sr=cfg.sr, max_seconds=121)
    alignment_note = "exact"
    expected = meta["encoded_samples"]
    if len(x) > expected and len(x) - expected <= 2048:
        # AAC/M4A decoders commonly append 0..1023 padding samples.  Trimming
        # only a small trailing surplus preserves the watermark frame grid.
        surplus = len(x) - expected
        x = x[:expected]
        alignment_note = f"trimmed {surplus} trailing samples"
    elif len(x) > expected and len(x) - expected > 2048:
        report = {"status": "unsupported_alignment", "reason": "sample count changed; no blind resynchronization implemented",
                  "expected_samples": expected, "received_samples": len(x)}
        save_json(out/"report.json", report); return report
    elif len(x) < expected:
        report = {"status": "unsupported_alignment", "reason": "sample count shortened; no blind resynchronization implemented",
                  "expected_samples": expected, "received_samples": len(x)}
        save_json(out/"report.json", report); return report
    if cfg.codec_gain_search:
        corrected = blind_codec_gain(x, cfg)
        if corrected is not x:
            alignment_note += "; blind codec gain applied"
            x = corrected
    start = time.perf_counter()
    if recover:
        y, detections, statuses = detect_and_recover(x, cfg, force=force)
        # FLOAT preserves failed or large estimates rather than clipping them unnoticed.
        write_audio(out/"recovered.wav", y, cfg.sr, "FLOAT")
    else:
        detections, _ = detect_signal(x, cfg); statuses = []
    report = {"status": "ok", "elapsed_seconds": time.perf_counter()-start,
              "alignment": alignment_note,
              **detection_report(detections, cfg, meta["original_samples"]),
              "force_recovery": force, "recovery_groups": statuses,
              "quality_note": "Produced estimates are not guaranteed improvements; score only with a separate reference."}
    save_json(out/"report.json", report)
    return json_ready(report)


def attack_file(source, metadata, out, spec):
    meta = load_json(metadata) if not isinstance(metadata, dict) else metadata
    cfg = packet_config(meta); out = fresh_directory(out)
    x, _, _ = read_audio(source, target_sr=cfg.sr, max_seconds=121)
    if len(x) != meta["encoded_samples"]: raise ValueError("source does not match metadata grid")
    result = apply_attack(x, cfg, spec, meta["original_samples"])
    write_audio(out/"attacked.wav", result.signal, cfg.sr)
    save_json(out/"attack.json", result.details)
    if result.sample_mask is not None:
        np.save(out/"truth_mask.npy", result.sample_mask, allow_pickle=False)
    return result


def evaluate_case(original, watermarked, attacked, recovered, detections, cfg, mask, *, speech=False):
    """Evaluation only. Inputs here must never be forwarded as receiver hints."""
    n = len(original)
    stats = {"embedding_snr_db": snr(original, watermarked[:n]),
             "attacked_snr_db": snr(original, attacked[:n]),
             "recovered_snr_db": snr(original, recovered[:n])}
    stats["global_gain_db"] = stats["recovered_snr_db"]-stats["attacked_snr_db"]
    if np.any(mask[:n]):
        sel = mask[:n]
        stats["region_before_snr_db"] = snr(original[sel], attacked[:n][sel])
        stats["region_after_snr_db"] = snr(original[sel], recovered[:n][sel])
        stats["region_gain_db"] = stats["region_after_snr_db"]-stats["region_before_snr_db"]
    truth = mask.reshape(-1, cfg.frame_len).any(axis=1)
    predicted = chronological_flags(detections, cfg)
    usable = np.arange(len(truth))*cfg.frame_len < n
    stats.update(confusion(truth[usable], predicted[usable]))
    order = frame_order(len(truth), cfg)
    grouped_truth = truth[order].reshape(-1, cfg.frames_per_group).any(axis=1)
    eligible = usable[order].reshape(-1, cfg.frames_per_group).any(axis=1)
    group_pred = np.array([d.group_tampered for d in detections])
    stats.update({"group_"+k: v for k, v in confusion(grouped_truth[eligible], group_pred[eligible]).items()})
    clean_detections, _ = detect_signal(watermarked, cfg)
    actual_bits = np.concatenate([f.reference_bits for g in detections for f in g.frames])
    # This is channel BER relative to the stored clean watermark, not the embedding payload.
    clean_bits = np.concatenate([f.reference_bits for g in clean_detections for f in g.frames])
    stats["channel_ber"] = bit_error_rate(clean_bits, actual_bits)
    stats["clean_flag_rate"] = float(np.mean(chronological_flags(clean_detections, cfg)[usable]))
    stats["lsd_recovered_db"] = log_spectral_distance(original[:n], recovered[:n], cfg.sr)
    stats["boundary_jump_ratio"] = boundary_jump_ratio(recovered[:n], cfg.frame_len)
    if speech: stats.update(speech_scores(original, recovered[:n], cfg.sr))
    return json_ready(stats)


def run_case(source, out, cfg, spec, *, force=False, speech=False, subtype="PCM_16", plots=False):
    out = fresh_directory(out)
    embedded = embed_file(source, out/"embed", cfg, subtype)
    meta = load_json(out/"embed"/"metadata.json")
    attack = attack_file(out/"embed"/"watermarked.wav", meta, out/"attack", spec)
    receive = receive_file(out/"attack"/"attacked.wav", meta, out/"receive", recover=True, force=force)
    result = {"status": receive["status"], "config_hash": cfg.fingerprint(), "force": force,
              "attack": attack.details, "embedding": embedded,
              "recovery_groups": receive.get("recovery_groups", [])}
    if receive["status"] == "ok" and attack.aligned:
        original, _, _ = read_audio(out/"embed"/"original.wav", target_sr=cfg.sr)
        watermarked, _, _ = read_audio(out/"embed"/"watermarked.wav", target_sr=cfg.sr, max_seconds=121)
        recovered, _, _ = read_audio(out/"receive"/"recovered.wav", target_sr=cfg.sr, max_seconds=121)
        attacked_stored, _, _ = read_audio(out/"attack"/"attacked.wav", target_sr=cfg.sr, max_seconds=121)
        detections, _ = detect_signal(blind_codec_gain(attacked_stored, cfg), cfg)
        result["metrics"] = evaluate_case(original, watermarked, attacked_stored, recovered, detections, cfg, attack.sample_mask, speech=speech)
        if plots:
            from .plotting import plot_case
            plot_case(out, original, watermarked[:len(original)], attacked_stored[:len(original)], recovered[:len(original)], cfg.sr, receive["frames"])
    save_json(out/"result.json", result)
    return json_ready(result)


def synthetic(path, sr=44100, duration=2., seed=0):
    """Synthetic harmonic/noise test signal, NOT speech or real evaluation data."""
    if not 0.2 <= duration <= 60: raise ValueError("synthetic duration must be 0.2..60 seconds")
    t = np.arange(round(sr*duration))/sr; rng = np.random.default_rng(seed)
    envelope = 0.55 + 0.35*np.sin(2*np.pi*2.7*t)**2
    x = envelope*(0.3*np.sin(2*np.pi*220*t) + 0.1*np.sin(2*np.pi*660*t)) + rng.normal(0, 0.004, len(t))
    write_audio(path, x, sr)
    return str(path)
