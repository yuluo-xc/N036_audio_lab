"""Final validation: three presets × two corpora × seven attacks."""
from __future__ import annotations

import glob
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# 2026-12-14 命名对调：finalval 数据生成时（2026-12-03）记录的 config_name 为旧命名
# （强档 = best_balanced、10 bit = best_recovery）。现行命名已对调为
# 恢复最佳 = best_recovery（强档）、恢复增强 = best_balanced（10 bit），
# 因此按当前预设名查询时需把旧名映射回去。
RECORDED_ALIAS = {"best_recovery": "best_balanced", "best_balanced": "best_recovery"}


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
    for path in glob.glob(str(ROOT / "outputs/finalval_*/checkpoints/*.json")):
        rows.append(json.loads(Path(path).read_text(encoding="utf-8-sig")))
    for dataset in ("test", "cet4"):
        print(f"\n=== {dataset} ===")
        print(f"{'preset':16s} {'n':>3s} {'embSNR':>7s} {'cleanFPR':>8s} {'rec20':>6s} {'FPR20':>6s} "
              f"{'gain20':>7s} {'gain40':>7s} {'rs8':>6s} {'rs16':>6s} {'rs22':>6s} {'mp3':>6s}")
        for cfg in ("paper_faithful", "best_recovery", "best_balanced"):
            recorded = RECORDED_ALIAS.get(cfg, cfg)
            cr = [r for r in rows if r["config_name"] == recorded and r["status"] == "ok"
                  and f"finalval_{dataset}_" in r.get("case_id", "")]
            if not cr:
                # case_id is a digest; infer the corpus from the sample id prefix instead.
                cr = [r for r in rows if r["config_name"] == recorded and r["status"] == "ok"
                      and r["sample_id"] in sample_ids(dataset)]
            at = lambda k: [r for r in cr if attack_key(r) == k]
            n, t20, t40 = at("none"), at("t20"), at("t40")
            rs8, rs16, rs22, mp3 = at("rs8"), at("rs16"), at("rs22"), at("mp3")
            print(f"{cfg:16s} {len(cr):3d} {fmt(avg(n,'embedding_snr_db'),2):>7s} "
                  f"{fmt(avg(n,'fpr')):>8s} {fmt(avg(t20,'recall')):>6s} {fmt(avg(t20,'fpr')):>6s} "
                  f"{fmt(avg(t20,'region_gain_db')):>7s} {fmt(avg(t40,'region_gain_db')):>7s} "
                  f"{fmt(avg(rs8,'fpr')):>6s} {fmt(avg(rs16,'fpr')):>6s} {fmt(avg(rs22,'fpr')):>6s} "
                  f"{fmt(avg(mp3,'fpr')):>6s}")


def sample_ids(dataset):
    doc = json.loads((ROOT / f"data/prepared_{dataset}/manifest.json").read_text(encoding="utf-8-sig"))
    return {r["id"] for r in doc["rows"]}


if __name__ == "__main__":
    main()
