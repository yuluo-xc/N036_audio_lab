"""Sequential, bounded experiments with per-case checkpoints and provenance."""
from __future__ import annotations
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime, timezone
import csv
import hashlib
import importlib.metadata
import itertools
import json
from pathlib import Path
import platform
import shutil
import sys
from threadpoolctl import threadpool_limits
import numpy as np
from .config import Config
from .io import load_json, save_json, file_hash
from .pipeline import preset, run_case
from .attacks import AttackUnavailable


def environment():
    versions = {}
    for name in ("numpy", "scipy", "PyWavelets", "soundfile", "matplotlib", "fastapi", "uvicorn", "pesq", "pystoi"):
        try: versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError: versions[name] = None
    return {"python": sys.version, "platform": platform.platform(), "packages": versions,
            "ffmpeg": bool(shutil.which("ffmpeg")), "backend": "CPU / NumPy-SciPy; GPU not required"}


def code_hash():
    h = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        h.update(path.name.encode()); h.update(path.read_bytes())
    return h.hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def collect_samples(manifests, split, limit):
    rows = []; groups = defaultdict(set); seen = set()
    for manifest_path in manifests:
        manifest_path = Path(manifest_path).resolve(); doc = load_json(manifest_path)
        if doc.get("format") != "n036-dataset-v1": raise ValueError("unsupported dataset manifest")
        for r in doc["rows"]:
            groups[r["source_group"]].add(r["split"])
            if r["split"] != split: continue
            p = (manifest_path.parent/r["path"]).resolve()
            if manifest_path.parent not in p.parents: raise ValueError("manifest path escapes prepared dataset")
            if file_hash(p) != r["sha256"]: raise ValueError(f"dataset file changed: {p}")
            if r["sha256"] in seen: continue
            seen.add(r["sha256"]); rows.append({**r, "source_path": str(p)})
    if any(len(v) > 1 for v in groups.values()):
        raise ValueError("source groups appear in both dev and test; fix manifest leakage")
    rows.sort(key=lambda r: (r["category"], r["id"]))
    if limit: rows = rows[:limit]
    if not rows: raise ValueError(f"no samples in split {split}; inspect manifest before running")
    return rows


def variants(spec):
    variants = []
    for entry in spec.get("variants", [{"name": "baseline", "preset": "paper_faithful"}]):
        base = preset(entry.get("preset", "paper_faithful"))
        grid = entry.get("grid", {})
        keys = sorted(grid)
        combos = list(itertools.product(*(grid[k] for k in keys))) if keys else [()]
        if len(combos) > 64: raise ValueError("at most 64 combinations per grid")
        for combo in combos:
            changes = {**entry.get("overrides", {}), **dict(zip(keys, combo))}
            name = entry["name"] + ("_"+digest(changes)[:6] if keys else "")
            try:
                cfg = Config.from_dict({**base.to_dict(), **changes})
                variants.append((name, cfg, bool(entry.get("force", False)), None))
            except (ValueError, TypeError) as exc:
                variants.append((name, None, False, str(exc)))
    return variants


def run_experiments(manifests, spec_path, out, *, split="test", limit=None, resume=False, keep_audio=False, progress=print):
    if split not in ("dev", "test"): raise ValueError("split must be dev or test")
    spec = load_json(spec_path)
    if spec.get("purpose") == "tuning" and split != "dev":
        raise ValueError("parameter tuning must use --split dev, not the test set")
    samples = collect_samples(manifests, split, limit)
    models = variants(spec); attacks = spec.get("attacks", [{"kind": "none"}])
    if len(attacks) > 100 or len(models) > 256: raise ValueError("experiment too large; split into smaller suites")
    signature = digest({"spec": spec, "samples": [(r["id"], r["sha256"]) for r in samples], "split": split,
                        "models": [(n, c.to_dict() if c else e, f) for n, c, f, e in models], "code": code_hash()})
    out = Path(out)
    if out.exists():
        if not resume or not (out/"run.json").exists(): raise ValueError("output exists; use a new directory or --resume")
        if load_json(out/"run.json")["signature"] != signature: raise ValueError("resume rejected: code/config/data/split changed")
    else:
        out.mkdir(parents=True)
        save_json(out/"run.json", {"signature": signature, "created_utc": datetime.now(timezone.utc).isoformat(),
                  "environment": environment(), "code_hash": code_hash(), "spec": spec, "split": split,
                  "samples": [{k:v for k,v in r.items() if k != "source_path"} for r in samples],
                  "models": [{"name": n, "config": c.to_dict() if c else None, "invalid": e, "force": f} for n,c,f,e in models]})
    rows = []; total = len(samples)*len(models)*len(attacks); step = 0
    threads = spec.get("blas_threads", 1)
    if type(threads) is not int or not 1 <= threads <= 8:
        raise ValueError("blas_threads must be an integer in [1,8]")
    with threadpool_limits(limits=threads):
        for sample, (name, cfg, force, invalid), attack in itertools.product(samples, models, attacks):
            step += 1
            attack = {**attack, "seed": int(attack.get("seed", spec.get("seed", 31)))}
            identifier = digest([signature, sample["id"], sample["sha256"], name, attack, force])[:24]
            checkpoint = out/"checkpoints"/(identifier+".json")
            if checkpoint.exists():
                rows.append(load_json(checkpoint)); progress(f"[{step}/{total}] resumed {identifier}"); continue
            row = {"case_id": identifier, "sample_id": sample["id"], "category": sample["category"],
                   "split": split, "config_name": name, "force": force, "attack_kind": attack["kind"],
                   "attack_ratio": attack.get("ratio"), "attack_parameters": json.dumps(attack, sort_keys=True)}
            case = out/"cases"/identifier
            # A previous interruption may have left an incomplete case. Preserve it.
            attempt = 1
            while case.exists():
                case = out/"cases"/f"{identifier}_retry{attempt}"; attempt += 1
            try:
                if invalid:
                    row.update(status="invalid_config", error=invalid)
                else:
                    result = run_case(sample["source_path"], case, cfg, attack, force=force,
                                      speech=bool(spec.get("speech_metrics", False) and sample.get("speech")),
                                      subtype=spec.get("subtype", "PCM_16"),
                                      plots=bool(spec.get("plots", keep_audio)))
                    row.update(status=result["status"], **result.get("metrics", {}))
                    row["reference_saturation_fraction"] = result["embedding"]["reference_saturation_fraction"]
                    row["embed_seconds"] = result["embedding"]["embed_seconds"]
                    row["attempted_groups"] = sum(s["recovered"] for s in result["recovery_groups"])
                    if not keep_audio:
                        for folder in ("embed", "attack", "receive"):
                            shutil.rmtree(case/folder)
            except AttackUnavailable as exc:
                row.update(status="skipped", error=str(exc))
            except Exception as exc:
                row.update(status="failed", error=f"{type(exc).__name__}: {exc}")
            save_json(checkpoint, row); rows.append(row)
            progress(f"[{step}/{total}] {name} / {attack['kind']}: {row['status']}")
    summarize(rows, out)
    return {"output": str(out), "counts": dict(Counter(r["status"] for r in rows)), "cases": len(rows)}


def summarize(rows, out):
    out = Path(out); fields = sorted(set().union(*(r.keys() for r in rows))) if rows else ["status"]
    with (out/"metrics.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
    groups = defaultdict(list)
    for row in rows:
        groups[(row["config_name"], row["attack_kind"], row.get("attack_parameters"), row["category"], row["force"])].append(row)
    summary = []
    for key, items in groups.items():
        entry = {"config": key[0], "attack": key[1], "parameters": key[2], "category": key[3], "force": key[4],
                 "total": len(items), "status_counts": dict(Counter(r["status"] for r in items))}
        for metric in ("embedding_snr_db", "recovered_snr_db", "region_gain_db", "recall", "fpr", "f1", "channel_ber"):
            values = [r[metric] for r in items if r["status"] == "ok" and r.get(metric) is not None and np.isfinite(r[metric])]
            entry[metric] = {"n": len(values), "mean": float(np.mean(values)) if values else None,
                             "std": float(np.std(values, ddof=1)) if len(values)>1 else None}
        summary.append(entry)
    save_json(out/"summary.json", summary)
    from .plotting import plot_summary
    plot_summary(rows, out)
