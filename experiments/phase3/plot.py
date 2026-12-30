"""Regenerate paper and README figures from the frozen synthetic output."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


LABELS = {"none": "None", "translation": "Translation", "weighted": "Weighted",
          "affine": "Affine", "homography": "Homography", "local": "Local",
          "adaptive": "Adaptive", "adaptive_scan": "Scan only", "adaptive_gated": "Gated",
          "translation_gated": "Translation", "homography_gated": "Homography",
          "lk_only": "Legacy LK", "hybrid": "Hybrid"}
COLORS = ["#2E627F", "#AB5529", "#137969", "#653B90"]


def style(axes):
    for axis in axes:
        axis.spines[["top", "right"]].set_visible(False)
        axis.grid(axis="y", alpha=.22)
        axis.set_axisbelow(True)


def plot(path):
    data = json.loads((path / "summary.json").read_text())
    methods = data["methods"]
    names = ["none", "translation", "weighted", "affine", "homography", "local",
             "adaptive", "adaptive_scan", "adaptive_gated"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.4), layout="constrained")
    for ax, key, title in zip(axes, ("successes", "false_detections"),
                              ("Correct estimates / 135 vibrating clips", "False returns / 60 stationary clips")):
        counts = [methods[n][key] for n in names]
        bars = ax.barh([LABELS[n] for n in names], counts, color=["#5F7B92"]*6 + ["#137969", "#B36C3E", "#653B90"])
        ax.bar_label(bars, padding=3, fontsize=9)
        ax.set_title(title, fontsize=11)
        ax.invert_yaxis()
        ax.set_xlim(0, max(counts)*1.16)
        ax.grid(axis="x", alpha=.22)
    style(axes)
    fig.savefig(path / "outcomes.png", dpi=180)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(10, 4.3), layout="constrained")
    for name, color in zip(["translation_gated", "homography_gated", "adaptive_gated", "lk_only"], COLORS):
        curve = data["risk_coverage"][name]
        axes[0].plot(curve["coverage"], curve["risk"], label=LABELS[name], color=color, lw=1.5)
        bins = curve["bins"]
        axes[1].plot([b["score"] for b in bins], [b["observed"] for b in bins], "o-",
                     label=LABELS[name], color=color, markersize=4)
    axes[0].set(xlabel="Fraction of all 195 clips returned", ylabel="Incorrect fraction among returns",
                title="Ranking by confidence")
    axes[1].plot([0, 1], [0, 1], color="#888888", linestyle="--", lw=1)
    axes[1].set(xlabel="Mean score in bin", ylabel="Observed success fraction", title="Calibration on scored clips")
    for ax in axes:
        ax.set(xlim=(0, 1), ylim=(-.02, 1.02))
        ax.legend(frameon=False, fontsize=8, loc="lower right")
    style(axes)
    fig.savefig(path / "reliability.png", dpi=180)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), layout="constrained")
    for ax, key, title in zip(axes, ("by_camera", "by_amplitude"), ("Camera motion", "Peak displacement (px)")):
        groups = list(methods["adaptive"][key])
        positions = np.arange(len(groups))
        for i, (name, color) in enumerate(zip(["translation", "affine", "homography", "adaptive"], COLORS)):
            successes = [methods[name][key][g]["successes"] for g in groups]
            ax.bar(positions + (i-1.5)*.19, successes, width=.18, label=LABELS[name], color=color)
        ax.set_xticks(positions, groups, rotation=20 if key == "by_camera" else 0)
        ax.set(title=title, ylabel="Correct vibrating clips", ylim=(0, 45 if key == "by_amplitude" else 27))
        ax.legend(frameon=False, fontsize=8, ncol=2, loc="upper left")
    style(axes)
    fig.savefig(path / "geometry.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("tmp/phase3"))
    plot(parser.parse_args().out)
