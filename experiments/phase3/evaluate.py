"""Run the frozen synthetic study. All reported estimators consume decoded video."""

import argparse
import csv
import json
import platform
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from statistics import mean, median
from tempfile import TemporaryDirectory
from time import perf_counter

import av
import cv2
import numpy as np
import scipy
from scipy.fft import rfft
from scipy.optimize import minimize
from scipy.special import expit
from scipy.stats import beta

from backend.geometry import METHODS as GEOMETRY
from backend.adaptive import calibration as legacy_model
from backend.adaptive import select as legacy_select
from backend.stabilizer import TrackingError
from backend.vision import analyze
from experiments.phase2.metrics import paired
from experiments.phase2.synthetic import vibration
from .synthetic import CAMERAS, HEIGHT, SPLITS, WIDTH, cases, render

DETECTORS = {name + "_gated": name for name in GEOMETRY}
DETECTORS.update(adaptive_scan="adaptive", no_coherence="adaptive", no_reference_error="adaptive")
LEGACY = ("lk_only", "hybrid")
METHODS = (*GEOMETRY, *DETECTORS, *LEGACY)
ALPHA = 0.10
RISK_METHODS = ("none_gated", "translation_gated", "affine_gated", "homography_gated", "adaptive_gated")


def tone(grid, signal):
    """Fit a reproducible spectral candidate even below the legacy FFT threshold."""
    t = np.asarray(grid, dtype=float)
    y = np.asarray(signal, dtype=float)
    if len(t) != len(y) or len(t) < 32 or t[-1] <= t[0] or not np.isfinite(y).all():
        raise ValueError("Invalid tone samples.")
    t = t - t[0]
    floor = max(.75, 2/t[-1])
    fs = (len(t)-1)/t[-1]
    n_fft = 8*len(t)
    y = y - np.polyval(np.polyfit(t, y, 1), t)
    fft = np.abs(rfft(y*np.hanning(len(t)), n=n_fft))
    low, high = int(np.ceil(n_fft*floor/fs)), int(np.floor(.45*n_fft))
    if low > high:
        raise ValueError("No usable frequency bins.")
    k = low + int(np.argmax(fft[low:high+1]))
    delta = 0.
    if low < k < high:
        lft, ctr, rgt = np.log(np.maximum(fft[k-1:k+2], 1e-15))
        curvature = lft - 2*ctr + rgt
        if curvature < 0:
            delta = float(np.clip((lft-rgt)/(2*curvature), -.5, .5))
    frequency = (k+delta)*fs/n_fft
    angle = 2*np.pi*frequency*t
    design = np.column_stack((np.sin(angle), np.cos(angle), t, np.ones(len(t))))

    def fit(part):
        return np.linalg.lstsq(design[part], y[part], rcond=None)[0]

    params = fit(slice(None))
    first, last = fit(slice(len(t)//2))[:2], fit(slice(len(t)//2, None))[:2]
    agreement = float(np.clip(2*(first @ last)/(first @ first + last @ last + 1e-16), 0., 1.))
    return {
        "frequency_hz": float(frequency), "amplitude_px": float(np.hypot(*params[:2])),
        "residual_rms_px": float(np.sqrt(np.mean((y-design @ params)**2))),
        "coherence": agreement, "signal_px": y,
    }


def evidence(candidate, validation_px=0., use_coherence=True):
    """Clip-level statistic. An empirical null calibrates the whole scan."""
    denominator = np.hypot(candidate["residual_rms_px"], np.hypot(.02, .5*validation_px))
    return float(candidate["amplitude_px"] / denominator * (candidate["coherence"] if use_coherence else 1.))


def null_rank_p(score, null_maxima):
    """Conservative one-sided rank p-value with ties counted against detection."""
    return (1 + sum(value >= score for value in null_maxima))/(1 + len(null_maxima))


def label(case, estimate):
    """The original joint tolerance, with a fixed subpixel-relative amplitude band."""
    return bool(case.amplitude_px and estimate
                and abs(estimate["frequency_hz"]-case.frequency_hz) <= .25
                and abs(estimate["amplitude_px"]-case.amplitude_px) <= .20*case.amplitude_px)


def rounded(value):
    return float(value) if value is not None and np.isfinite(value) else None


def row(case, method, measurement, available, error="", stat=None, p=None, diagnostic=None, extra=None):
    diagnostic = diagnostic or {}
    estimate = measurement if available else None
    truth_peak = case.amplitude_px
    return {
        "clip": f"{case.block}/{case.camera}", "synthetic": True, **asdict(case), "method": method,
        "success": label(case, estimate), "raw_success": label(case, measurement), "accepted": bool(estimate),
        "reason": error, "statistic": stat, "p_value": p, "score": None,
        "frequency_est_hz": estimate and estimate["frequency_hz"],
        "peak_est_px": estimate and estimate["amplitude_px"],
        "frequency_candidate_hz": measurement and measurement["frequency_hz"],
        "peak_candidate_px": measurement and measurement["amplitude_px"],
        "error_hz": abs(estimate["frequency_hz"]-case.frequency_hz) if estimate and truth_peak else None,
        "peak_error_px": abs(estimate["amplitude_px"]-truth_peak) if estimate and truth_peak else None,
        "trace_rmse_px": None, "truth_exposure_peak_px": case.truth_peak_exposed,
        "validation_error_px": rounded(diagnostic.get("validation_error_px")),
        "reference_inlier_fraction": rounded(diagnostic.get("reference_inlier_fraction")),
        "heldout_fraction": rounded(diagnostic.get("heldout_fraction")),
        "anchor_error_px": rounded(diagnostic.get("anchor_error_px")),
        "target_coverage": rounded(diagnostic.get("target_coverage")),
        "camera_rms_px": rounded(diagnostic.get("camera_rms_px")),
        "condition": rounded(diagnostic.get("condition")),
        "models": json.dumps(diagnostic.get("model_counts", {}), sort_keys=True),
        "target_inliers": rounded(extra and extra.get("target_inliers")),
        "legacy_selection": extra and extra.get("legacy_selection"),
        "coherence": measurement and measurement.get("coherence"),
    }


def attach_trace(row_, measurement, grid, case):
    if row_["accepted"]:
        truth = vibration(case, np.asarray(grid))
        truth = truth - np.polyval(np.polyfit(grid, truth, 1), grid)
        row_["trace_rmse_px"] = float(np.sqrt(np.mean((measurement["signal_px"]-truth)**2)))
    return row_


def extract(geometry, case, model):
    grid = geometry.get("grid_s", [])
    times = geometry.get("times_s", [])
    diagnostics = geometry.get("diagnostics", {})
    measurements = geometry.get("measurements", {})
    errors = geometry.get("errors", {})
    track_errors = geometry.get("track_errors", {})
    paths = geometry.get("traces_px", {})
    for method in GEOMETRY:
        measure = measurements.get(method)
        reason = "" if measure else errors.get(method) or track_errors.get(method) or geometry.get("fatal", "No estimate.")
        result = row(case, method, measure, bool(measure), reason, diagnostic=diagnostics.get(method), extra=geometry)
        yield attach_trace(result, measure, grid, case)
    candidates = {}
    for method, base in DETECTORS.items():
        diagnostic = diagnostics.get(base, {})
        candidate = None
        error = track_errors.get(base) or geometry.get("fatal", "No valid trace.")
        if base in paths:
            if base not in candidates:
                candidates[base] = tone(grid, np.interp(grid, times, paths[base]))
            candidate = candidates[base]
        p = statistic = None
        accepted = candidate is not None
        if accepted:
            error = ""
            ref_err = rounded(diagnostic.get("validation_error_px"))
            use_reference = method != "no_reference_error" and ref_err is not None
            statistic = evidence(candidate, ref_err if use_reference else 0., method != "no_coherence")
            if model and method != "adaptive_scan":
                p = null_rank_p(statistic, model[method]["null_maxima"])
                accepted = p <= ALPHA
                if not accepted:
                    error = "Stationary-null gate"
        result = row(case, method, candidate, accepted, error, statistic, p, diagnostic, geometry)
        if candidate and model:
            result["score"] = float(expit(model[method]["intercept"] + model[method]["slope"]*np.log1p(statistic)))
        yield attach_trace(result, candidate, grid, case)


def legacy(video, case, methods=("lk_relative", "phase_relative")):
    try:
        result = analyze(video, case.target, reference=case.reference, methods=methods)
    except TrackingError as error:
        result = {"measurements": {}, "errors": {}, "fatal": str(error)}
    decision = legacy_select(result, legacy_model())
    return result, decision


def run_legacy(video, case):
    result, decision = legacy(video, case)
    for method, selected in (("lk_only", "lk_relative"), ("hybrid", decision["chosen"])):
        estimate = result["measurements"].get(selected)
        score = decision["scores"].get(selected)
        accepted = estimate is not None and score is not None and score >= .6
        error = "" if accepted else (result.get("fatal") or result["errors"].get(selected, "Legacy confidence gate"))
        output = row(case, method, estimate, accepted, error, score, extra={"legacy_selection": selected})
        output["score"] = score
        yield attach_trace(output, estimate, result.get("grid_s", []), case)


def calibrate(rows):
    """Fit monotone rank scores and freeze the absolute stationary-null gate."""
    out = {}
    for method in DETECTORS:
        method_rows = [r for r in rows if r["method"] == method]
        maxima = {}
        for r in method_rows:
            if r["amplitude_px"] == 0:
                maxima[r["block"]] = max(maxima.get(r["block"], -1.),
                                         r["statistic"] if r["statistic"] is not None else -1.)
        valid = [r for r in method_rows if r["statistic"] is not None]
        design = np.log1p([r["statistic"] for r in valid])
        correct = np.asarray([r["raw_success"] for r in valid], dtype=float)

        def loss(params):
            a, b = params
            logit = a + b*design
            residual = expit(logit)-correct
            return (np.sum(np.logaddexp(0, logit)-correct*logit) + .5*(a*a+b*b),
                    np.asarray([residual.sum()+a, residual @ design+b]))

        fitted = minimize(loss, [0., 0.], jac=True, bounds=[(None, None), (0., None)], method="L-BFGS-B")
        if not fitted.success:
            raise RuntimeError(f"{method} confidence fit failed: {fitted.message}")
        a, b = fitted.x
        out[method] = {"null_maxima": list(maxima.values()), "null_blocks": len(maxima),
                       "scored_cases": len(valid), "intercept": float(a), "slope": float(b), "alpha": ALPHA}
    return out


def risk(rows):
    available = [r for r in rows if r["score"] is not None]
    ranked = sorted(available, key=lambda r: (-r["score"], -r["statistic"], r["clip"]))
    bins = []
    for lo in np.arange(5)/5:
        in_bin = [r for r in ranked if lo <= r["score"] and (r["score"] < lo+.2 or lo == .8)]
        if in_bin:
            bins.append({"n": len(in_bin), "score": mean(r["score"] for r in in_bin),
                         "observed": mean(r["raw_success"] for r in in_bin)})
    errors = np.cumsum([not r["raw_success"] for r in ranked])
    return {
        "scored_clips": len(ranked), "brier": mean((r["score"]-r["raw_success"])**2 for r in ranked) if ranked else None,
        "ece": sum(b["n"]*abs(b["score"]-b["observed"]) for b in bins)/len(ranked) if ranked else None,
        "bins": bins, "coverage": [i/len(rows) for i in range(1, len(ranked)+1)],
        "risk": (errors/np.arange(1, len(ranked)+1)).tolist(),
    }


def metrics(rows):
    moving = [r for r in rows if r["amplitude_px"]]
    static = [r for r in rows if not r["amplitude_px"]]
    accepted = [r for r in moving if r["accepted"]]
    blocks = {r["block"] for r in static}
    false_blocks = {r["block"] for r in static if r["accepted"]}
    f, n = len(false_blocks), len(blocks)
    interval = ([float(beta.ppf(.025, f, n-f+1)) if f else 0.,
                 float(beta.ppf(.975, f+1, n-f)) if f != n else 1.] if n else None)
    return {
        "moving": len(moving), "successes": sum(r["success"] for r in moving), "returns": len(accepted),
        "frequency_mae_hz": mean(r["error_hz"] for r in accepted) if accepted else None,
        "peak_mae_px": mean(r["peak_error_px"] for r in accepted) if accepted else None,
        "trace_rmse_px": mean(r["trace_rmse_px"] for r in accepted) if accepted else None,
        "static": len(static), "false_detections": sum(r["accepted"] for r in static),
        "static_blocks": n, "false_blocks": f, "false_block_fraction_ci95": interval,
        "abstention_reasons": dict(Counter(r["reason"] for r in rows if not r["accepted"])),
    }


def summarize(rows, timings):
    by_method = {method: [r for r in rows if r["method"] == method] for method in METHODS}
    results = {}
    for name, values in by_method.items():
        durations = [entry["elapsed_ms"] for entry in timings if entry["method"] == name]
        results[name] = {
            **metrics(values), "timed_clips": len(durations), "median_ms": median(durations) if durations else None,
            "by_camera": {c: metrics([r for r in values if r["camera"] == c]) for c in CAMERAS},
            "by_background": {b: metrics([r for r in values if r["background"] == b])
                              for b in sorted({r["background"] for r in values})},
            "by_amplitude": {str(a): metrics([r for r in values if r["amplitude_px"] == a])
                             for a in sorted({r["amplitude_px"] for r in values if r["amplitude_px"]})},
        }
    comparisons = {}
    for a, b in (("adaptive", "translation"), ("adaptive", "affine"), ("adaptive", "homography"),
                 ("adaptive_gated", "adaptive_scan"), ("adaptive_gated", "adaptive"),
                 ("adaptive_gated", "no_coherence"), ("adaptive_gated", "no_reference_error"),
                 ("adaptive_gated", "homography_gated"), ("adaptive", "unanchored"),
                 ("adaptive_gated", "unanchored_gated"), ("lk_only", "hybrid")):
        moving = lambda m: [r for r in by_method[m] if r["amplitude_px"]]
        stationary = lambda m: [dict(r, success=r["accepted"]) for r in by_method[m] if not r["amplitude_px"]]
        comparisons[f"{a}_vs_{b}"] = {
            "moving_success": paired(moving(a), moving(b)), "static_false_detections": paired(stationary(a), stationary(b)),
        }
    return {
        "synthetic": True, "image_px": [WIDTH, HEIGHT],
        "platform": platform.platform(), "python": platform.python_version(), "cv2": cv2.__version__,
        "av": av.__version__, "scipy": scipy.__version__, "numpy": np.__version__,
        "opencv_threads": cv2.getNumThreads(), "methods": results, "paired": comparisons,
        "risk_coverage": {m: risk(by_method[m]) for m in (*RISK_METHODS, *LEGACY)},
    }


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def analyze_clip(video, case, methods=GEOMETRY):
    from backend.geometry import analyze_geometry

    try:
        return analyze_geometry(video, case.target, reference=case.reference, methods=methods)
    except TrackingError as error:
        return {"fatal": str(error)}


def time_clip(video, case, model):
    names = (*GEOMETRY, "adaptive_gated", *LEGACY)
    order = np.random.default_rng(case.texture_seed + CAMERAS.index(case.camera)).permutation(names)
    for method in order:
        start = perf_counter()
        if method in LEGACY:
            sources = ("lk_relative",) if method == "lk_only" else ("lk_relative", "phase_relative")
            legacy(video, case, sources)
        else:
            base = "adaptive" if method == "adaptive_gated" else method
            result = analyze_clip(video, case, (base,))
            if method == "adaptive_gated" and base in result.get("traces_px", {}):
                grid = result["grid_s"]
                candidate = tone(grid, np.interp(grid, result["times_s"], result["traces_px"][base]))
                error = rounded(result.get("diagnostics", {}).get(base, {}).get("validation_error_px"))
                statistic = evidence(candidate, error or 0.)
                null_rank_p(statistic, model[method]["null_maxima"])
                expit(model[method]["intercept"] + model[method]["slope"]*np.log1p(statistic))
        yield {"block": case.block, "camera": case.camera, "method": method,
               "elapsed_ms": 1000*(perf_counter()-start)}


def prepare(split, root):
    root.mkdir(parents=True, exist_ok=True)
    for i, case in enumerate(cases(split)):
        filename = root / f"{case.block}-{case.camera}.mp4"
        if not filename.is_file():
            temporary = filename.with_suffix(".tmp.mp4")
            render(case, temporary)
            temporary.replace(filename)
        if (i+1) % 20 == 0:
            print(f"Rendered {split}: {i+1} clips", flush=True)


def run(split, out, root, model):
    prepare(split, root)
    rows, timings = [], []
    for i, case in enumerate(cases(split)):
        video = str(root / f"{case.block}-{case.camera}.mp4")
        rows.extend(extract(analyze_clip(video, case), case, model))
        rows.extend(run_legacy(video, case))
        if split == "final" and i < 10:
            timings.extend(time_clip(video, case, model))
        if (i+1) % 10 == 0:
            print(f"Evaluated {split}: {i+1} clips", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / f"{split}.csv", rows)
    if split == "calibration":
        model = calibrate(rows)
        (out/"calibration.json").write_text(json.dumps(model, indent=2, allow_nan=False)+"\n")
    if split == "final":
        write_csv(out / "runtime.csv", timings)
        metadata = {"splits": SPLITS, "alpha": ALPHA, **summarize(rows, timings)}
        (out/"summary.json").write_text(json.dumps(metadata, indent=2, allow_nan=False)+"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=SPLITS)
    parser.add_argument("--out", type=Path, default=Path("tmp/phase3"))
    parser.add_argument("--videos", type=Path, help="Optional directory for reusable generated clips.")
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    cv2.setNumThreads(1)
    model = None
    if args.split == "final" and not args.prepare_only:
        model = json.loads((args.out/"calibration.json").read_text())
    with TemporaryDirectory() as work:
        root = args.videos or Path(work)
        if args.prepare_only:
            if not args.videos:
                parser.error("--prepare-only needs --videos")
            prepare(args.split, root)
        else:
            run(args.split, args.out, root, model)


if __name__ == "__main__":
    main()
