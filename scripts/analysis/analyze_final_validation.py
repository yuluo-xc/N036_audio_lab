"""Final validation: three presets x two corpora x seven attacks.

数据来源（与 docs/PROJECT_REPORT.md §4.5 的表口径一致）：
  paper_faithful          -> outputs/finalval_{ds}_pf/
  best_balanced (10 bit)  -> outputs/finalval_{ds}_balanced/
  best_recovery (强档)     -> outputs/ortho_{ds}_on/   现行 best_recovery 的 7 攻击全量复核
  outputs/finalval_{ds}_recovery/ 是 2026-12-02 复核前的旧版强档快照（嵌入 SNR 25.21），仅作对照。
"""
from __future__ import annotations

import glob
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SOURCES = {
    "paper_faithful": "finalval_{ds}_pf",
    "best_balanced": "finalval_{ds}_balanced",
    "best_recovery": "ortho_{ds}_on",
}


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


def load(dataset, preset):
    files = glob.glob(str(ROOT / "outputs" / SOURCES[preset].format(ds=dataset) / "checkpoints/*.json"))
    rows = [json.loads(Path(p).read_text(encoding="utf-8-sig")) for p in files]
    return [r for r in rows if r.get("status") == "ok"]


def main():
    for dataset in ("test", "cet4"):
        print(f"\n=== {dataset} ===")
        print(f"{'preset':16s} {'n':>3s} {'embSNR':>7s} {'cleanFPR':>8s} {'rec20':>6s} {'FPR20':>6s} "
              f"{'gain20':>7s} {'gain40':>7s} {'rs8':>6s} {'rs16':>6s} {'rs22':>6s} {'mp3':>6s}")
        for cfg in ("paper_faithful", "best_balanced", "best_recovery"):
            cr = load(dataset, cfg)
            at = lambda k: [r for r in cr if attack_key(r) == k]
            n, t20, t40 = at("none"), at("t20"), at("t40")
            rs8, rs16, rs22, mp3 = at("rs8"), at("rs16"), at("rs22"), at("mp3")
            print(f"{cfg:16s} {len(cr):3d} {fmt(avg(n,'embedding_snr_db'),2):>7s} "
                  f"{fmt(avg(n,'fpr')):>8s} {fmt(avg(t20,'recall')):>6s} {fmt(avg(t20,'fpr')):>6s} "
                  f"{fmt(avg(t20,'region_gain_db')):>7s} {fmt(avg(t40,'region_gain_db')):>7s} "
                  f"{fmt(avg(rs8,'fpr')):>6s} {fmt(avg(rs16,'fpr')):>6s} {fmt(avg(rs22,'fpr')):>6s} "
                  f"{fmt(avg(mp3,'fpr')):>6s}")


if __name__ == "__main__":
    main()
