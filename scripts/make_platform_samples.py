"""Generate the platform submission samples by calling the public /platform/process endpoint.

Usage:
    python scripts/make_platform_samples.py --out outputs/_platform_run

Reads the LibriSpeech test clip data/prepared_test/audio/002eabe29df5f71c.wav
(5.0 s, speaker 6930, 6930-75918-0001.flac) and runs two controlled demos
through the real HTTP contract (TestClient, same code path the platform uses):

  run1: preset=best_recovery, tamper_type=zero_range, 0.30-0.60 s  -> figure + wav + report
  run2: preset=best_recovery, tamper_type=random_frames, ratio 0.2 -> recovered.wav + report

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
SOURCE = ROOT / "data" / "prepared_test" / "audio" / "002eabe29df5f71c.wav"
METHOD = "group_36_audio_watermark"
RUNS = {
    "run1": {"preset": "best_recovery", "tamper_type": "zero_range", "tamper_start": 0.3, "tamper_end": 0.6},
    "run2": {"preset": "best_recovery", "tamper_type": "random_frames", "tamper_ratio": 0.2},
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "outputs" / "_platform_run"))
    args = parser.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SOURCE, out / "input.wav")

    from audio_watermark.web import create_app
    client = TestClient(create_app(out / "web"))
    wav = (out / "input.wav").read_bytes()
    for name, params in RUNS.items():
        response = client.post("/platform/process",
                               files={"audio": ("input.wav", wav, "audio/wav")},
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
    samples = out / "samples"; samples.mkdir(exist_ok=True)
    shutil.copyfile(out / "input.wav", samples / "input.wav")
    shutil.copyfile(out / "run1" / "detection_recovery.png", samples / "detected_recovered_zero_range.png")
    shutil.copyfile(out / "run2" / "recovered.wav", samples / "recovered_random20_best_recovery.wav")
    for path in sorted(samples.iterdir()):
        print("sample: %-40s %8d bytes" % (path.name, path.stat().st_size))


if __name__ == "__main__":
    main()
