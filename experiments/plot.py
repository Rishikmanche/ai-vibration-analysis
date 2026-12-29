"""Render the held-out comparison and reliability figure from summary.json."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

NAMES = ["lk_raw", "lk_relative", "phase_relative", "adaptive", "no_gate", "equal_mix"]
LABELS = ["Raw LK", "Relative LK", "Phase", "Adaptive", "No gate", "Equal mix"]
COLORS = ["#687c91", "#2a6894", "#029281", "#5843c8", "#b18ad4", "#e4932b"]


def plot(summary, destination):
    results = [summary["methods"][name] for name in NAMES]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.5), layout="constrained")
    fig.suptitle("Held-out synthetic test  |  288 vibrating clips · 32 fps · 320 × 180 px",
                 fontsize=14, fontweight="bold")
    for ax, key, title in zip(axes, ["successes", "frequency_mae_hz", "peak_mae_px"],
                              ["Joint success (% of all clips)", "Frequency MAE (Hz)", "Peak MAE (px)"]):
        values = [m[key] for m in results]
        if key == "successes":
            values = [100*v/m["clips"] for v, m in zip(values, results)]
        bars = ax.barh(LABELS, values, color=COLORS)
        ax.bar_label(bars, fmt="%.1f" if key == "successes" else "%.3f", padding=3, fontsize=9)
        ax.set_title(title, fontsize=11)
        ax.invert_yaxis()
        ax.margins(x=0.25)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_axisbelow(True)
        ax.grid(axis="x", alpha=0.2)
    fig.savefig(destination / "comparison.png", dpi=180)
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(13, 4.5), layout="constrained")
    fig.suptitle("Held-out synthetic robustness and reliability", fontsize=14, fontweight="bold")
    for ax, field, title in zip(axes, ["amplitude_px", "blur_px"], ["Peak (px)", "Vertical blur (px)"]):
        groups = results[1]["by"][field]
        for pos, i in enumerate([1, 2, 3]):
            values = [100 * m["successes"] / m["clips"] for m in results[i]["by"][field].values()]
            ax.bar(np.arange(len(groups)) + (pos-1)*0.25, values, 0.23, color=COLORS[i], label=LABELS[i])
        ax.set_xticks(range(len(groups)), list(groups))
        ax.set_title(title)
        ax.set_ylim(0, 105)
        ax.set_ylabel("Joint success (%)")
        ax.legend(frameon=False, fontsize=8, loc="upper left")
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_axisbelow(True)
        ax.grid(axis="y", alpha=0.2)
    ax = axes[2]
    ax.plot([0, 1], [0, 1], "--", color="#687c91")
    for b in summary["reliability"]["bins"]:
        ax.scatter(b["mean_score"], b["accuracy"], s=25 + b["count"], color=COLORS[3])
        ax.annotate(str(b["count"]), (b["mean_score"], b["accuracy"]), xytext=(0, 9),
                    textcoords="offset points", ha="center", fontsize=9)
    ax.set(xlim=(-0.04, 1.04), ylim=(-0.04, 1.1), title="Reliability before gating (bin counts)",
           xlabel="Mean predicted probability", ylabel="Observed success")
    fig.savefig(destination / "robustness.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    path = Path("results")
    plot(json.loads((path / "summary.json").read_text()), path)
