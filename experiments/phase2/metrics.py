"""Paired analysis, coverage and failure accounting for the fixed final design."""
from collections import Counter, defaultdict

import numpy as np

from backend.compensation import POLICIES

METHODS = (*POLICIES, "lk_gate", "hybrid")
SCORED = ("lk_gate", "hybrid", "weighted")


def estimate_rows(rows):
    return [r for r in rows if r["frequency_est_hz"] is not None]


def average(rows, key):
    values = [r[key] for r in rows if r[key] is not None]
    return float(np.mean(values)) if values else None


def failure(row):
    if row["frequency_est_hz"] is None:
        message = row["reason"]
        if "reference" in message.lower() or "background" in message.lower():
            return "reference"
        if "Peak" in message or "periodic motion" in message:
            return "spectral"
        return "tracking"
    if row["success"]:
        return "success"
    bad_f = row["error_hz"] > 0.25
    bad_a = row["peak_error_px"] > 0.20 * row["amplitude_px"]
    return "both" if bad_f and bad_a else ("frequency" if bad_f else "amplitude")


def metrics(rows):
    valid = estimate_rows(rows)
    return {
        "n": len(rows), "successes": sum(r["success"] for r in rows), "estimates": len(valid),
        "frequency_mae_hz": average(valid, "error_hz"), "peak_mae_px": average(valid, "peak_error_px"),
        "trace_rmse_px": average(valid, "trace_rmse_px"), "signed_peak_bias_px": average(valid, "signed_peak_bias_px"),
        "peak_mae_vs_exposure_px": average(valid, "peak_error_vs_exposure_px"),
        "average_strength": average(rows, "strength"), "outcomes": dict(Counter(map(failure, rows))),
    }


def paired(new, old):
    """Paired success difference with scene-block bootstrap and exact block sign randomization."""
    first = {r["clip"]: r for r in new}
    second = {r["clip"]: r for r in old}
    if first.keys() != second.keys() or not first:
        raise ValueError("Paired metrics need matching clip IDs.")
    grouped = defaultdict(list)
    for key, a in first.items():
        grouped[a["block"]].append(int(a["success"]) - int(second[key]["success"]))
    diffs = np.array([sum(v) for v in grouped.values()])
    sizes = np.array([len(v) for v in grouped.values()])
    generator = np.random.default_rng(154)
    draw = generator.integers(len(diffs), size=(5000, len(diffs)))
    boot = diffs[draw].sum(axis=1) / sizes[draw].sum(axis=1)
    dist = {0: 1.}
    for value in diffs:
        updated = defaultdict(float)
        for s, p in dist.items():
            updated[s+int(value)] += p/2
            updated[s-int(value)] += p/2
        dist = updated
    total = int(diffs.sum())
    return {"delta": total / len(first), "n": len(first), "blocks": len(diffs),
            "wins": sum(a["success"] and not second[k]["success"] for k, a in first.items()),
            "losses": sum(second[k]["success"] and not a["success"] for k, a in first.items()),
            "ci95": np.quantile(boot, [0.025, 0.975]).tolist(),
            "signflip_p": sum(p for s, p in dist.items() if abs(s) >= abs(total))}


def rank(rows, key="score"):
    return sorted([r for r in rows if r[key] is not None], key=lambda r: (-r[key], r["clip"]))


def selective(rows, model):
    ranked = rank(rows)
    scored = np.array([r["score"] for r in ranked])
    truth = np.array([r["success"] for r in ranked], dtype=float)
    if not len(ranked):
        return {"scored": 0, "curve": [], "bins": [], "brier": None, "ece": None}
    bins = []
    for i in range(5):
        low, high = i/5, (i+1)/5
        mask = (scored >= low) & ((scored < high) if i < 4 else (scored <= high))
        if mask.any():
            bins.append({"low": low, "n": int(mask.sum()), "mean_score": float(scored[mask].mean()),
                         "observed": float(truth[mask].mean())})
    raw = np.array([r["score_raw"] for r in ranked]) if ranked[0]["score_raw"] is not None else None
    threshold = model["threshold"]
    accepted = [r for r in ranked if r["score"] >= threshold]
    raw_gate = [r for r in ranked if r["score_raw"] is not None and r["score_raw"] >= 0.60]
    cumulative_errors = np.cumsum(1-truth)
    curve = [{"accepted": i, "coverage": i/len(rows), "risk": float(cumulative_errors[i-1]/i)}
             for i in range(1, len(ranked)+1)]

    def gate(values):
        return {"accepted": len(values), "coverage": len(values)/len(rows),
                "incorrect": sum(not r["success"] for r in values),
                "static_false_detections": sum(not r["amplitude_px"] for r in values)}

    return {
        "scored": len(ranked), "n": len(rows), "threshold": threshold, "frozen_gate": gate(accepted),
        "legacy_060_gate": gate(raw_gate) if raw is not None else None, "curve": curve, "bins": bins,
        "brier": float(np.mean((scored-truth)**2)),
        "raw_brier": float(np.mean((raw-truth)**2)) if raw is not None else None,
        "ece": sum(b["n"] * abs(b["mean_score"]-b["observed"]) for b in bins) / len(ranked),
    }


def matched_coverage(rows):
    lk, hybrid = (rank(rows[m]) for m in ("lk_gate", "hybrid"))
    n = len(rows["lk_gate"])
    common = min(len(lk), len(hybrid))
    if not common:
        return []
    out = []
    for k in sorted({min(common, n//4), min(common, n//2), common} - {0}):
        a, b = lk[:k], hybrid[:k]
        left, right = {r["clip"] for r in a}, {r["clip"] for r in b}
        # Compare correct-and-returned yield in the whole paired set, including nulls.
        def offered(method_rows, accepted):
            return [dict(r, success=(r["success"] and r["clip"] in accepted)) for r in method_rows]
        out.append({"accepted_each": k, "coverage": k/n,
                    "lk_risk": sum(not r["success"] for r in a)/k,
                    "hybrid_risk": sum(not r["success"] for r in b)/k,
                    "common_accepted": len(left & right),
                    "paired_yield": paired(offered(rows["hybrid"], right), offered(rows["lk_gate"], left))})
    return out


def summarize(rows, timings, models):
    by_method = {m: [r for r in rows if r["method"] == m] for m in METHODS}
    active = {m: [r for r in v if r["amplitude_px"]] for m, v in by_method.items()}
    results = {}
    for method, data in active.items():
        controls = [r for r in by_method[method] if not r["amplitude_px"]]
        by = {}
        for key in ("camera", "amplitude_px", "background", "crf", "shutter", "texture", "geometry", "gain", "noise_sd"):
            by[key] = {str(k): metrics([r for r in data if r[key] == k]) for k in sorted({r[key] for r in data})}
        micro = [r for r in data if r["amplitude_px"] == 0.08]
        by["micro_camera"] = {k: metrics([r for r in micro if r["camera"] == k])
                              for k in sorted({r["camera"] for r in micro})}
        by["micro_shutter"] = {str(k): metrics([r for r in micro if r["shutter"] == k])
                               for k in sorted({r["shutter"] for r in micro})}
        elapsed = [r["elapsed_ms"] for r in timings if r["method"] == method]
        results[method] = {**metrics(data), "by": by, "static_controls": len(controls),
                           "static_detections": len(estimate_rows(controls)),
                           "runtime_n": len(elapsed), "median_clip_ms": float(np.median(elapsed)) if elapsed else None}
    contrasts = {"weighted_vs_full": ("weighted", "full"), "binary_vs_full": ("binary", "full"),
                 "none_vs_full": ("none", "full"), "auto_vs_manual": ("auto_weighted", "weighted"),
                 "without_spatial": ("no_spatial", "weighted"), "without_residual": ("no_residual", "weighted"),
                 "without_noise": ("no_noise", "weighted")}
    camera_names = sorted({r["camera"] for r in active["full"]})
    comparisons = {}
    for label, (a, b) in contrasts.items():
        comparisons[label] = {"all": paired(active[a], active[b])}
        for camera in camera_names:
            comparisons[label][camera] = paired([r for r in active[a] if r["camera"] == camera],
                                               [r for r in active[b] if r["camera"] == camera])
    auto = by_method["auto_weighted"]
    by_scene = {}
    for scene in sorted({r["background"] for r in auto}):
        group = [r for r in auto if r["background"] == scene]
        chosen = [r for r in group if r["reference_available"]]
        decoys = [r for r in chosen if r["decoy_fraction"] >= 0.5]
        by_scene[scene] = {"n": len(group), "available": len(chosen), "decoy": len(decoys),
                           "successful_decoy": sum(r["success"] for r in decoys),
                           "average_decoy_strength": average(decoys, "strength"),
                           "failed_before_reference": sum(r["reference_available"] is None for r in group)}
    scored = {method: selective(by_method[method], models[method]) for method in SCORED}
    return {"methods": results, "paired": comparisons, "selective": scored,
            "matched": matched_coverage(by_method), "automatic_selection": by_scene}
