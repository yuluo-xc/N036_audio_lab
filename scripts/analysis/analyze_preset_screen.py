"""Merge preset-screen and combo-screen checkpoints into one comparison table."""
from __future__ import annotations

import glob
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def collect(pattern):
    rows = []
    for path in glob.glob(str(ROOT / pattern)):
        rows.append(json.loads(Path(path).read_text(encoding="utf-8-sig")))
    return rows


def attack_key(row):
    spec = json.loads(row["attack_parameters"]) if row.get("attack_parameters") else {}
    kind = row["attack_kind"]
    if kind == "random_frames":
        return f"t{int(spec['ratio']*100)}"
    if kind == "mp3":
        return "mp3_64"
    if kind == "resample":
        return f"rs{spec['target_sr']//1000}k"
    return kind


def avg(rows, key):
    vals = [r[key] for r in rows if r.get(key) is not None and isinstance(r[key], (int, float))]
    return statistics.mean(vals) if vals else None


def fmt(v, d=3):
    return "  n/a" if v is None else f"{v:>{d+4}.{d}f}"


def main() -> None:
    rows = collect("outputs/preset_v*/checkpoints/*.json") + collect("outputs/combo_v*/checkpoints/*.json")
    configs = sorted({r["config_name"] for r in rows})
    print(f"{'config':26s} {'n':>3s} {'embSNR':>8s} {'cleanFPR':>9s} {'rec20':>7s} {'FPR20':>7s} "
          f"{'gain20':>8s} {'gain40':>8s} {'mp3FPR':>8s} {'rs8FPR':>8s}")
    for cfg in configs:
        cr = [r for r in rows if r["config_name"] == cfg and r["status"] == "ok"]
        def at(kind):
            return [r for r in cr if attack_key(r) == kind]
        none, t20, t40, mp3, rs = at("none"), at("t20"), at("t40"), at("mp3_64"), at("rs8k")
        print(f"{cfg:26s} {len(cr):3d} "
              f"{fmt(avg(none,'embedding_snr_db'),2):>8s} {fmt(avg(none,'fpr')):>9s} "
              f"{fmt(avg(t20,'recall')):>7s} {fmt(avg(t20,'fpr')):>7s} "
              f"{fmt(avg(t20,'region_gain_db')):>8s} {fmt(avg(t40,'region_gain_db')):>8s} "
              f"{fmt(avg(mp3,'fpr')):>8s} {fmt(avg(rs,'fpr')):>8s}")


if __name__ == "__main__":
    main()
