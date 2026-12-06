"""Compare alpha_normalize settings across corpora."""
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
        return "rs8"
    return kind


def avg(rows, key):
    vals = [r[key] for r in rows if r.get(key) is not None and isinstance(r[key], (int, float))]
    return statistics.mean(vals) if vals else None


def fmt(v, d=3):
    return " n/a" if v is None else f"{v:.{d}f}"


def ids(corpus):
    doc = json.loads((ROOT / f"data/prepared_{corpus}/manifest.json").read_text(encoding="utf-8-sig"))
    return {r["id"] for r in doc["rows"]}


def main():
    rows = []
    for path in glob.glob(str(ROOT / "outputs/alpha_*/checkpoints/*.json")):
        rows.append(json.loads(Path(path).read_text(encoding="utf-8-sig")))
    for corpus in ("test", "cet4"):
        print(f"\n=== {corpus} ===")
        print(f"{'variant':12s} {'n':>3s} {'embSNR':>7s} {'recall':>7s} {'FPR20':>6s} "
              f"{'gain20':>7s} {'gain40':>7s} {'rs8FPR':>7s}")
        for tag in ("off", "t05", "t08"):
            cr = [r for r in rows if r["config_name"] == f"alpha_{tag}" and r["status"] == "ok"
                  and r["sample_id"] in ids(corpus)]
            at = lambda k: [r for r in cr if attack_key(r) == k]
            n, t20, t40, rs = at("none"), at("t20"), at("t40"), at("rs8")
            print(f"{tag:12s} {len(cr):3d} {fmt(avg(n,'embedding_snr_db'),2):>7s} "
                  f"{fmt(avg(t20,'recall')):>7s} {fmt(avg(t20,'fpr')):>6s} "
                  f"{fmt(avg(t20,'region_gain_db')):>7s} {fmt(avg(t40,'region_gain_db')):>7s} "
                  f"{fmt(avg(rs,'fpr')):>7s}")


if __name__ == "__main__":
    main()
