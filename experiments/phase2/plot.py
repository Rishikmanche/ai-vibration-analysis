"""Draw Phase 2 figures from the recorded summary without rerunning the benchmark."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

NAMES = {"none": "None", "full": "Full", "binary": "Binary", "weighted": "Weighted",
         "lk_gate": "Gated LK", "hybrid": "Hybrid", "auto_weighted": "Auto weighted"}
COLORS = {"none": "#687c91", "full": "#28668b", "binary": "#c47724", "weighted": "#5942b7",
          "lk_gate": "#167e70", "hybrid": "#bd5827", "auto_weighted": "#a6527e"}


def style(ax, axis="y"):
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis=axis, alpha=0.22)


def compensation(summary, out):
    methods = summary["methods"]
    modes = ["still", "translation", "rotation", "perspective"]
    order = ["none", "full", "binary", "weighted", "auto_weighted"]
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.6), layout="constrained")
    fig.suptitle("Camera compensation · held-out synthetic clips", fontsize=14, weight="bold")
    ax = axes[0]
    for i, name in enumerate(order):
        group = methods[name]["by"]["camera"]
        values = [100*group[c]["successes"]/group[c]["n"] for c in modes]
        ax.bar(np.arange(4) + (i-2)*0.16, values, 0.15, color=COLORS[name], label=NAMES[name])
    ax.set_xticks(range(4), [v.title() for v in modes])
    ax.set(ylabel="Joint success (% of vibrating clips)", title="By camera motion", ylim=(0, 105))
    ax.legend(frameon=False, ncol=2, loc="upper right", fontsize=8)
    style(ax)

    contrasts = summary["paired"]["weighted_vs_full"]
    ax = axes[1]
    groups = ["all", *modes]
    values = np.array([contrasts[g]["delta"] for g in groups])*100
    ci = np.array([contrasts[g]["ci95"] for g in groups])*100
    ax.axvline(0, color="#7c818b", ls="--")
    ax.errorbar(values, range(len(groups)), xerr=[values-ci[:, 0], ci[:, 1]-values],
                marker="o", capsize=4, color=COLORS["weighted"], ls="none")
    ax.set_yticks(range(len(groups)), [m.title() for m in groups])
    ax.invert_yaxis()
    ax.set(xlabel="Weighted minus full (percentage points)", title="Paired difference · 95% block bootstrap interval")
    style(ax, "x")
    fig.savefig(out / "compensation.png", dpi=170)
    plt.close(fig)


def confidence(summary, out):
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.7), layout="constrained")
    fig.suptitle("Selective estimation · final synthetic set including stationary controls",
                 fontsize=13, weight="bold")
    axes[1].plot([0, 1], [0, 1], "--", color="#888e9b", lw=1)
    for name, m in summary["selective"].items():
        curve, bins = m["curve"], m["bins"]
        color = COLORS[name]
        axes[0].plot([r["coverage"] for r in curve], [r["risk"] for r in curve], lw=1.6,
                     label=NAMES[name], color=color, ls="--" if name == "hybrid" else "-")
        gate = m["frozen_gate"]
        if gate["accepted"]:
            axes[0].scatter(gate["coverage"], gate["incorrect"]/gate["accepted"], s=38, color=color)
        axes[1].plot([b["mean_score"] for b in bins], [b["observed"] for b in bins],
                     "o-", label=NAMES[name], color=color)
    axes[0].set(xlabel="Coverage (fraction of all clips)", ylabel="Risk (incorrect among accepted)",
                title="Risk–coverage · dots show calibration-set thresholds", ylim=(-0.02, 1.02), xlim=(0, 1))
    axes[1].set(xlabel="Mean predicted probability", ylabel="Observed success",
                title="Reliability among scored estimates", ylim=(-0.02, 1.02), xlim=(0, 1))
    for ax in axes:
        style(ax)
        ax.legend(frameon=False)
    fig.savefig(out / "confidence.png", dpi=170)
    plt.close(fig)


def micro_motion(summary, out):
    methods = summary["methods"]
    order = ["none", "full", "binary", "weighted", "auto_weighted"]
    categories = [("success", "Correct", "#277c6c"), ("amplitude", "Peak only", "#b38ae3"),
                  ("frequency", "Frequency only", "#5c74bd"), ("both", "Both errors", "#ca6659"),
                  ("tracking", "Tracking failure", "#8b949e"), ("reference", "Reference failure", "#414a55"),
                  ("spectral", "FFT rejection", "#d2a736")]
    fig, ax = plt.subplots(figsize=(9.5, 4.2), layout="constrained")
    bottom = np.zeros(len(order))
    positions = [NAMES[n] for n in order]
    for key, label, color in categories:
        counts = [methods[name]["by"]["amplitude_px"]["0.08"]["outcomes"].get(key, 0) for name in order]
        ax.bar(positions, counts, bottom=bottom, label=label, color=color)
        bottom += counts
    ax.set(title="Why estimates fail at 0.08 px · held-out synthetic clips", ylabel="Clips")
    style(ax)
    ax.legend(frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.10), fontsize=9)
    fig.savefig(out / "subpixel.png", dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results/phase2"))
    out = parser.parse_args().out
    data = json.loads((out / "summary.json").read_text())
    compensation(data, out)
    confidence(data, out)
    micro_motion(data, out)
