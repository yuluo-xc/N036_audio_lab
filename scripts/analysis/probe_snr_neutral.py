# -*- coding: utf-8 -*-
"""探针脚本：SNR 无损的恢复增强候选（q 下调 / m 放大 + k 同步放大 / QR）。
只读 test 子集 8 段，20% random_frames，按 (variant, clip) 多进程并行直接调 run_case。
配置显式来自 preset 内容，不依赖预设命名方向。
结果写到 outputs/_probe_q/results.json 与 stdout。
"""
import glob
import json
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "_probe_q"
CLIPS = sorted(glob.glob(str(ROOT / "data" / "prepared_test" / "audio" / "*.wav")))[:8]
ATTACK = {"kind": "random_frames", "ratio": 0.2}
# 变体：strong = 恢复最佳预设（880/3级/M110/k400/8bit/QR/24bit动态码/盲增益, q=3.5 r_max=128）
#       rec10 = 恢复增强预设（884/2级/M44/k160/10bit, q=3.5 r_max=512）
VARIANTS = ["strong_base", "strong_q2.5", "strong_m20_k800", "rec10_base", "rec10_qr"]


def make_cfg(name):
    from audio_watermark.pipeline import preset

    if name.startswith("strong"):
        cfg = preset("best_balanced")
    else:
        cfg = preset("best_recovery")
    over = {}
    if name == "strong_q2.5":
        over = {"q": 2.5}
    elif name == "strong_m20_k800":
        over = {"frames_per_group": 20, "refs_per_group": 800}
    elif name == "rec10_qr":
        over = {"orthonormal_measurements": True}
    if over:
        from dataclasses import replace

        cfg = replace(cfg, **over)
    return cfg


def task(args):
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    os.environ.setdefault("MKL_NUM_THREADS", "1")
    variant, i, clip = args
    from audio_watermark.pipeline import run_case

    cfg = make_cfg(variant)
    case = OUT / "cases" / variant / f"{i:02d}"
    t = time.time()
    try:
        res = run_case(clip, case, cfg, ATTACK)
        m = res.get("metrics", {})
        row = {"variant": variant, "i": i, "clip": Path(clip).name, "status": res["status"],
               "gain": m.get("region_gain_db"), "rec_snr": m.get("recovered_snr_db"),
               "emb_snr": m.get("embedding_snr_db"), "recall": m.get("recall"), "fpr": m.get("fpr"),
               "attempted": sum(g.get("recovered", 0) for g in res.get("recovery_groups", [])),
               "seconds": round(time.time() - t, 1)}
    except Exception as exc:  # noqa: BLE001
        row = {"variant": variant, "i": i, "clip": Path(clip).name, "status": "failed",
               "error": f"{type(exc).__name__}: {exc}"}
    (OUT / "rows").mkdir(parents=True, exist_ok=True)
    (OUT / "rows" / f"{variant}__{i:02d}.json").write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")
    print(f"[{variant}] {i+1}/{len(CLIPS)} {row.get('status')} gain={row.get('gain')} rec={row.get('rec_snr')} ({row.get('seconds')}s)", flush=True)
    return row


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    t_all = time.time()
    tasks = [(v, i, c) for v in VARIANTS for i, c in enumerate(CLIPS)]
    with Pool(8) as pool:
        rows = pool.map(task, tasks, chunksize=1)
    (OUT / "results.json").write_text(json.dumps({"attack": ATTACK, "clips": [Path(c).name for c in CLIPS], "rows": rows},
                                                 ensure_ascii=False, indent=1), encoding="utf-8")
    import numpy as np

    for v in VARIANTS:
        ok = [r for r in rows if r["variant"] == v and r["status"] == "ok" and r.get("gain") is not None]
        if not ok:
            print(f"{v}: NO OK ({sum(1 for r in rows if r['variant']==v and r['status']!='ok')} failed)", flush=True)
            continue
        print(f"{v}: n={len(ok)} gain_mean={np.mean([r['gain'] for r in ok]):+.3f} (std {np.std([r['gain'] for r in ok], ddof=1) if len(ok)>1 else 0:.3f}) "
              f"rec_snr={np.mean([r['rec_snr'] for r in ok]):.2f} emb_snr={np.mean([r['emb_snr'] for r in ok]):.2f} "
              f"attempted={np.mean([r['attempted'] for r in ok]):.1f} recall={np.mean([r['recall'] for r in ok]):.3f} fpr={np.mean([r['fpr'] for r in ok]):.3f} "
              f"sec={np.mean([r['seconds'] for r in ok]):.0f}", flush=True)
    print(f"done in {time.time()-t_all:.0f}s", flush=True)


if __name__ == "__main__":
    sys.exit(main())
