"""Local corpus preparation. Never downloads or extracts an archive."""
from __future__ import annotations
import hashlib
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from math import gcd
from .io import save_json, file_hash, write_audio
from .pipeline import fresh_directory


def prepare_dataset(source, out, *, sr=44100, seconds=5., limit=100, category="speech", group_by="file", split="auto", seed=73):
    source = Path(source).resolve()
    if not source.is_dir(): raise ValueError("dataset source must be a local directory")
    if not 0.5 <= seconds <= 30 or not 1 <= limit <= 100000 or sr not in (16000, 44100):
        raise ValueError("invalid dataset duration/limit/sample rate")
    if group_by not in ("file", "speaker") or split not in ("auto", "dev", "test"):
        raise ValueError("invalid split/grouping mode")
    out_path = Path(out).resolve()
    if out_path == source or source in out_path.parents:
        raise ValueError("output must be outside source directory (avoid ingesting generated audio)")
    out = fresh_directory(out_path)
    rows, errors = [], []
    files = sorted(p for p in source.rglob("*") if p.suffix.lower() in (".wav", ".flac") and p.is_file())
    if not files: raise ValueError("no WAV/FLAC found; download/convert the corpus first")
    for path in files:
        if len(rows) >= limit: break
        relative = path.relative_to(source).as_posix()
        # For LibriSpeech: .../<speaker>/<chapter>/<utterance>.flac
        if group_by == "speaker":
            candidates = [p for p in path.relative_to(source).parts[:-1] if p.isdigit()]
            if not candidates:
                raise ValueError("speaker mode needs numeric LibriSpeech speaker folders; otherwise use file mode or supply a curated manifest")
            group = category + ":speaker:" + candidates[0]
        else:
            group = category + ":recording:" + file_hash(path)
        partition = split
        if split == "auto":
            bucket = int(hashlib.sha256(f"{seed}:{group}".encode()).hexdigest()[:8], 16) % 100
            partition = "dev" if bucket < 30 else "test"
        try:
            with sf.SoundFile(str(path)) as stream:
                if stream.channels > 8 or stream.samplerate <= 0: raise ValueError("invalid channels/rate")
                chunk = round(seconds*stream.samplerate)
                for offset in range(0, len(stream)-chunk+1, chunk):
                    if len(rows) >= limit: break
                    stream.seek(offset); audio = stream.read(chunk, dtype="float64", always_2d=True).mean(axis=1)
                    if not np.isfinite(audio).all(): raise ValueError("non-finite audio")
                    g = gcd(sr, stream.samplerate)
                    if sr != stream.samplerate: audio = resample_poly(audio, sr//g, stream.samplerate//g)
                    uid = hashlib.sha256(f"{relative}:{offset}:{sr}:{category}".encode()).hexdigest()[:16]
                    dest = out/"audio"/f"{uid}.wav"; write_audio(dest, audio, sr)
                    rows.append({"id": uid, "path": dest.relative_to(out).as_posix(), "sha256": file_hash(dest),
                                 "category": category, "speech": category.lower() == "speech", "split": partition,
                                 "source_group": group, "source_file": relative, "source_offset": offset,
                                 "source_sr": stream.samplerate, "sr": sr, "seconds": len(audio)/sr})
        except (RuntimeError, ValueError) as exc:
            errors.append({"file": relative, "error": str(exc)})
    save_json(out/"manifest.json", {"format": "n036-dataset-v1", "seed": seed, "rows": rows,
                                   "errors": errors, "notice": "replacement corpus, not the authors' private corpus"})
    if not rows: raise ValueError("no usable segments; see manifest errors / reduce segment duration")
    return {"manifest": str(out/"manifest.json"), "segments": len(rows), "errors": len(errors),
            "dev": sum(r["split"] == "dev" for r in rows), "test": sum(r["split"] == "test" for r in rows)}
