"""Compare split-payload tolerance variants on tamper recall and resample FPR."""
from __future__ import annotations

import glob
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def attack_key(row):
    spec = json.loads(row["attack_parameters"]) if row.get("attack_parameters") else {}
    kind = row["attack_kind"]
    if kind == "random_frames":
        return f"t{int(spec['ratio']*100)}"
    if kind == "resample":
        return f"rs{spec['target_sr']//1000}"
    if kind == "mp3":
        return "mp3"
    return kind


def avg(rows, key):
    vals = [r[key] for r in rows if r.get(key) is not None and isinstance(r[key], (int, float))]
    return statistics.mean(vals) if vals else None


def fmt(v, d=3):
    return " n/a" if v is None else f"{v:.{d}f}"


def main():
    rows = []
    for path in glob.glob(str(ROOT / "outputs/split_tol*/checkpoints/*.json")):
        rows.append(json.loads(Path(path).read_text(encoding="utf-8-sig")))
    configs = sorted({r["config_name"] for r in rows})
    print(f"{'config':14s} {'n':>3s} {'embSNR':>7s} {'rec20':>6s} {'rec40':>6s} {'FPR20':>6s} "
          f"{'gain20':>7s} {'gain40':>7s} {'rs8':>6s} {'rs16':>6s} {'rs22':>6s} {'mp3':>6s}")
    for cfg in configs:
        cr = [r for r in rows if r["config_name"] == cfg and r["status"] == "ok"]
        at = lambda k: [r for r in cr if attack_key(r) == k]
        n, t20, t40 = at("none"), at("t20"), at("t40")
        rs8, rs16, rs22, mp3 = at("rs8"), at("rs16"), at("rs22"), at("mp3")
        print(f"{cfg:14s} {len(cr):3d} {fmt(avg(n,'embedding_snr_db'),2):>7s} "
              f"{fmt(avg(t20,'recall')):>6s} {fmt(avg(t40,'recall')):>6s} {fmt(avg(t20,'fpr')):>6s} "
              f"{fmt(avg(t20,'region_gain_db')):>7s} {fmt(avg(t40,'region_gain_db')):>7s} "
              f"{fmt(avg(rs8,'fpr')):>6s} {fmt(avg(rs16,'fpr')):>6s} {fmt(avg(rs22,'fpr')):>6s} "
              f"{fmt(avg(mp3,'fpr')):>6s}")


if __name__ == "__main__":
    main()
