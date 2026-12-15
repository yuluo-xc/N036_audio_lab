"""Generate the platform submission samples by calling the public /platform/process endpoint.

Usage:
    python scripts/make_platform_samples.py --out outputs/_platform_run

Reads the LibriSpeech test clip data/prepared_test/audio/002eabe29df5f71c.wav
(5.0 s, speaker 6930, 6930-75918-0001.flac), the CET4 listening clip
data/prepared_cet4/audio/d3bb9bfdf764a7a8.wav (5.0 s, louder host level) and a
1.9x amplified copy of the test clip (peak 0.96, no clipping), and runs four
controlled demos through the real HTTP contract (TestClient, same code path the
platform uses):

  run1: test 1x, preset=best_recovery, zero_range 0.30-0.60 s  -> figure + wav + report
  run2: test 1x, preset=best_recovery, random_frames ratio 0.2 -> recovered.wav + report
  run3: CET4 1x (louder), preset=best_recovery, zero_range     -> recovered wav (better recovery)
  run4: test 1.9x, preset=best_recovery, zero_range            -> figure (SNR up, gain flat)

The script copies the files used as platform samples to ``--out`` and prints
the metrics quoted in the method README / PR body.
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
TEST_SOURCE = ROOT / "data" / "prepared_test" / "audio" / "002eabe29df5f71c.wav"
CET4_SOURCE = ROOT / "data" / "prepared_cet4" / "audio" / "d3bb9bfdf764a7a8.wav"
AMPLIFY = 1.9
METHOD = "group_n036_audio_watermark"
RUNS = {
    "run1": {"preset": "best_recovery", "tamper_type": "zero_range", "tamper_start": 0.3, "tamper_end": 0.6},
    "run2": {"preset": "best_recovery", "tamper_type": "random_frames", "tamper_ratio": 0.2},
    "run3": {"preset": "best_recovery", "tamper_type": "zero_range", "tamper_start": 0.3, "tamper_end": 0.6},
    "run4": {"preset": "best_recovery", "tamper_type": "zero_range", "tamper_start": 0.3, "tamper_end": 0.6},
}
# name -> (sample input file, source clip, gain, sample output file)
SAMPLE_IO = {
    "run1": ("input.wav", TEST_SOURCE, 1.0, "detected_recovered_zero_range.png"),
    "run2": ("input.wav", TEST_SOURCE, 1.0, "recovered_random20_best_recovery.wav"),
    "run3": ("input_cet4.wav", CET4_SOURCE, 1.0, "recovered_cet4_zero_range.wav"),
    "run4": ("input_amplified_1p9x.wav", TEST_SOURCE, AMPLIFY, "detected_recovered_amplified_zero_range.png"),
}
ARTIFACT_FILE = {
    "detected_recovered_zero_range.png": "detection_recovery.png",
    "recovered_random20_best_recovery.wav": "recovered.wav",
    "recovered_cet4_zero_range.wav": "recovered.wav",
    "detected_recovered_amplified_zero_range.png": "detection_recovery.png",
}


def _wav_bytes(clip: Path, gain: float) -> bytes:
    """Read a clip and optionally amplify it (float, hard-limited to 0.999)."""
    import numpy as np
    import soundfile as sf

    data, sr = sf.read(str(clip), dtype="float32")
    if data.ndim > 1:
        data = data.mean(axis=1)
    if gain != 1.0:
        data = np.clip(data * gain, -0.999, 0.999)
    tmp = clip.parent / f"_tmp_{clip.stem}_x{gain}.wav"
    sf.write(str(tmp), data, sr, subtype="PCM_16")
    payload = tmp.read_bytes()
    tmp.unlink()
    return payload


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "outputs" / "_platform_run"))
    args = parser.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    for name in ("run1", "run2", "run3", "run4"):
        target = out / name
        if target.exists():
            shutil.rmtree(target)

    from audio_watermark.web import create_app
    client = TestClient(create_app(out / "web"))
    for name, params in RUNS.items():
        sample_in, clip, gain, sample_out = SAMPLE_IO[name]
        wav = _wav_bytes(clip, gain)
        if gain == 1.0:
            (out / sample_in).write_bytes(wav)
        else:
            (out / sample_in).write_bytes(wav)
        response = client.post("/platform/process",
                               files={"audio": (sample_in, wav, "audio/wav")},
                               data={"method_id": METHOD, "parameters": json.dumps(params)},
                               headers={"Origin": "http://localhost:5173"})
        response.raise_for_status()
        body = response.json()
        target = out / name; target.mkdir(exist_ok=True)
        for artifact in body["artifacts"]:
            data = client.get("/platform/" + artifact["url"]).content
            (target / artifact["filename"]).write_bytes(data)
        report = json.loads((target / "report.json").read_text(encoding="utf-8"))
        metrics = report.get("metrics") or {}
        print(f"[{name}] {body['message']}")
        print(f"  artifacts: {[a['filename'] for a in body['artifacts']]}")
        print("  embedding_snr_db=%.2f  flagged=%s/%s  flagged_groups=%s" % (
            report["embedding"]["embedding_snr_db"], report["detection"]["n_flagged_frames"],
            report["detection"]["n_frames"], report["detection"]["n_flagged_groups"]))
        print("  intervals=%s  recall=%s  fpr=%s  region_gain_db=%s  recovered_snr_db=%s  lsd=%s" % (
            report["detection"]["flagged_intervals_seconds"], metrics.get("recall"), metrics.get("fpr"),
            metrics.get("region_gain_db"), metrics.get("recovered_snr_db"), metrics.get("lsd_recovered_db")))

    # Files published as platform samples.
    samples = out / "samples"
    if samples.exists():
        shutil.rmtree(samples)
    samples.mkdir(exist_ok=True)
    for name, (sample_in, clip, gain, sample_out) in SAMPLE_IO.items():
        src = out / sample_in if (out / sample_in).exists() else None
        if src is not None:
            shutil.copyfile(src, samples / sample_in)
        art = out / name / ARTIFACT_FILE[sample_out]
        shutil.copyfile(art, samples / sample_out)
    # de-duplicate shared inputs (input.wav was written twice)
    for path in sorted(samples.iterdir()):
        print("sample: %-40s %8d bytes" % (path.name, path.stat().st_size))


if __name__ == "__main__":
    main()
