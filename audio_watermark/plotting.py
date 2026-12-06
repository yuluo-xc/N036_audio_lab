"""Headless plots with matching CSV data, one scale per panel, no invented scores."""
from pathlib import Path
import csv
import numpy as np
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from scipy.signal import stft

SURFACE = "#fcfcfb"; INK = "#0b0b0b"; GRID = "#e1e0d9"
BLUE = "#2a78d6"; ORANGE = "#eb6834"; AQUA = "#1baf7a"


def style(ax):
    ax.set_facecolor(SURFACE); ax.grid(True, color=GRID, linewidth=0.5)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(colors=INK, labelsize=9)


def envelope(x, sr, points=1200):
    edges = np.linspace(0, len(x), min(points, len(x))+1, dtype=int)
    return ((edges[:-1]+edges[1:])/(2*sr),
            np.array([np.min(x[a:b]) for a, b in zip(edges[:-1], edges[1:])]),
            np.array([np.max(x[a:b]) for a, b in zip(edges[:-1], edges[1:])]))


def plot_case(out, original, watermarked, attacked, recovered, sr, frames):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    signals = [original, watermarked, attacked, recovered]
    names = ["Original (preprocessed)", "Stored watermark", "Attacked", "Recovered estimate"]
    peak = max(max(np.max(np.abs(x)), 0.05) for x in signals)
    fig, axes = plt.subplots(4, 1, figsize=(11, 8), sharex=True, layout="constrained")
    fig.set_facecolor(SURFACE)
    csvrows = []
    for i, (ax, x, label) in enumerate(zip(axes, signals, names)):
        t, low, high = envelope(x, sr)
        style(ax); ax.fill_between(t, low, high, color=BLUE, alpha=0.8)
        ax.set_title(label, loc="left", fontsize=11); ax.set_ylabel("Amplitude")
        ax.set_ylim(-peak*1.08, peak*1.08)
        if i == 2:
            first = True
            for f in frames:
                if f["tampered"]:
                    ax.axvspan(f["start_seconds"], f["end_seconds"], color="#d03b3b", alpha=.16,
                               label="Flagged frame" if first else None)
                    first = False
            if not first: ax.legend(loc="upper right")
        for a, b, c in zip(t, low, high): csvrows.append([label, a, b, c])
    axes[-1].set_xlabel("Time (s)")
    fig.savefig(out/"waveforms.png", dpi=130); plt.close(fig)
    with (out/"waveforms.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["stage", "time_s", "min", "max"]); w.writerows(csvrows)
    fig, axes = plt.subplots(2, 1, figsize=(11, 6), layout="constrained")
    fig.set_facecolor(SURFACE)
    for ax, x, label in zip(axes, (original, recovered), (names[0], names[-1])):
        nperseg = min(512, len(x)); freq, t, z = stft(x, fs=sr, nperseg=nperseg, noverlap=nperseg//2)
        power = 20*np.log10(np.maximum(np.abs(z), 1e-6))
        im = ax.pcolormesh(t, freq, power, shading="auto", cmap="Blues", vmin=-100, vmax=0)
        ax.set_ylim(0, min(8000, sr/2)); ax.set_ylabel("Hz"); ax.set_xlabel("Time (s)")
        ax.set_title(label, loc="left", fontsize=11); fig.colorbar(im, ax=ax, label="Magnitude (dB re 1)")
        np.savez_compressed(out/("spectrum_original.npz" if label == names[0] else "spectrum_recovered.npz"), time=t, frequency=freq, db=power)
    fig.savefig(out/"spectra.png", dpi=130); plt.close(fig)


def plot_summary(rows, out):
    """Facet by config and attack so categorical colors never cycle."""
    from collections import defaultdict
    out = Path(out)
    grouped = defaultdict(list)
    for row in rows:
        if row.get("status") == "ok": grouped[(row.get("config_name"), row.get("attack_kind"), row.get("force"), row.get("category"))].append(row)
    chart_index = []
    for panel, (key, items) in enumerate(sorted(grouped.items(), key=lambda x: str(x[0]))):
        for metric, label in (("recovered_snr_db", "Global recovered SNR (dB)"), ("region_gain_db", "Damaged-region gain (dB)"), ("recall", "Frame recall"), ("fpr", "False positive rate")):
            values = defaultdict(list)
            for r in items:
                val, ratio = r.get(metric), r.get("attack_ratio")
                if val is not None and ratio is not None and np.isfinite(float(val)):
                    values[float(ratio)].append(float(val))
            if not values: continue
            xs = sorted(values); means = [np.mean(values[x]) for x in xs]
            fig, ax = plt.subplots(figsize=(7, 4), layout="constrained"); fig.set_facecolor(SURFACE); style(ax)
            ax.plot(xs, means, color=BLUE, linewidth=2, marker="o", markersize=8)
            ax.set_xlabel("Requested damage fraction"); ax.set_ylabel(label)
            ax.set_title(f"{key[0]} / {key[1]} / {key[3]} / force={key[2]}", loc="left", fontsize=10)
            ax.annotate(f"{means[-1]:.3g}", (xs[-1], means[-1]), xytext=(4, 8), textcoords="offset points", color=INK)
            name = f"summary_{panel}_{metric}.png"; fig.savefig(out/name, dpi=130); plt.close(fig)
            chart_index.append({"file": name, "config": key[0], "attack": key[1], "force": key[2], "category": key[3], "metric": metric})
    from .io import save_json
    save_json(out/"charts.json", chart_index)
