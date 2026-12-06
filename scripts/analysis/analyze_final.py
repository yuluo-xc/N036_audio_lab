"""Unified comparison of the two main presets and the all-in-one candidates."""
from __future__ import annotations

import glob
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = ["outputs/final_pair_*/checkpoints/*.json", "outputs/final_all_*/checkpoints/*.json"]


def attack_key(row):
    spec = json.loads(row["attack_parameters"]) if row.get("attack_parameters") else {}
    kind = row["attack_kind"]
    if kind == "random_frames":
        return f"t{int(spec['ratio']*100)}"
    if kind == "mp3":
        return "mp3"
    if kind == "resample":
        return "rs8k"
    return kind


def avg(rows, key):
    vals = [r[key] for r in rows if r.get(key) is not None and isinstance(r[key], (int, float))]
    return statistics.mean(vals) if vals else None


def fmt(v, d=3):
    return " n/a" if v is None else f"{v:.{d}f}"


def main() -> None:
    rows = []
    for pattern in PATTERNS:
        for path in glob.glob(str(ROOT / pattern)):
            rows.append(json.loads(Path(path).read_text(encoding="utf-8-sig")))
    configs = sorted({r["config_name"] for r in rows})
    print(f"{'config':22s} {'n':>3s} {'embSNR':>7s} {'cleanFPR':>8s} {'rec20':>6s} {'FPR20':>6s} "
          f"{'gain20':>7s} {'gain40':>7s} {'mp3FPR':>7s} {'8kFPR':>7s}")
    for cfg in configs:
        cr = [r for r in rows if r["config_name"] == cfg and r["status"] == "ok"]
        at = lambda k: [r for r in cr if attack_key(r) == k]
        none, t20, t40, mp3, rs = at("none"), at("t20"), at("t40"), at("mp3"), at("rs8k")
        print(f"{cfg:22s} {len(cr):3d} {fmt(avg(none,'embedding_snr_db'),2):>7s} "
              f"{fmt(avg(none,'fpr')):>8s} {fmt(avg(t20,'recall')):>6s} {fmt(avg(t20,'fpr')):>6s} "
              f"{fmt(avg(t20,'region_gain_db')):>7s} {fmt(avg(t40,'region_gain_db')):>7s} "
              f"{fmt(avg(mp3,'fpr')):>7s} {fmt(avg(rs,'fpr')):>7s}")


if __name__ == "__main__":
    main()
