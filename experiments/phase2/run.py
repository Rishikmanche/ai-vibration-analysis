"""Collect development/calibration data or evaluate the frozen Phase 2 protocol."""
import argparse
import csv
from dataclasses import asdict
import json
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
from time import perf_counter

import av
import cv2
import numpy as np
import scipy
from scipy.optimize import minimize
from scipy.special import expit, logit

from backend import adaptive as legacy
from backend.compensation import POLICIES, analyze_compensation, detrend, rms
from backend.stabilizer import TrackingError
from backend.vision import analyze
from experiments.evaluate import correct, fit
from .synthetic import Case, camera_matrix, cases, render, vibration

SCORED = ("lk_gate", "hybrid", "weighted")
RUNTIME = {
    "none": ("none",), "full": ("full",), "binary": ("binary",),
    "weighted": ("weighted",), "auto_weighted": ("auto_weighted",),
    "lk_gate": ("lk_relative",), "hybrid": legacy.CANDIDATES,
}


def new_result(video, case, policies=POLICIES):
    try:
        return analyze_compensation(video, case.target, case.reference, policies=policies), ""
    except TrackingError as error:
        return {}, str(error)


def old_result(video, case, methods=legacy.CANDIDATES):
    try:
        args = analyze(video, case.target, reference=case.reference, methods=methods)
    except TrackingError as error:
        return {"measurements": {}, "errors": {}}, {"scores": {}, "chosen": None}, str(error)
    return args, legacy.select(args, legacy.calibration()), ""


def decoy_coverage(region, decoys):
    if not decoys:
        return 0.
    covered = np.zeros((region.height, region.width), dtype=bool)
    for box in decoys:
        x0 = max(0, box.x - region.x)
        x1 = min(region.width, box.x + box.width - region.x)
        y0 = max(0, box.y - region.y)
        y1 = min(region.height, box.y + box.height - region.y)
        if x1 > x0 and y1 > y0:
            covered[y0:y1, x0:x1] = True
    return float(covered.mean())


def base_row(case, method, value, error, truth):
    values = {
        "frequency_est_hz": None, "peak_est_px": None, "error_hz": None, "peak_error_px": None,
        "signed_peak_bias_px": None, "peak_error_vs_exposure_px": None, "trace_rmse_px": None,
    }
    if value:
        peak, freq = value["amplitude_px"], value["frequency_hz"]
        values.update(frequency_est_hz=freq, peak_est_px=peak,
                      trace_rmse_px=rms(np.asarray(value["signal_px"]) - truth))
        if case.amplitude_px:
            values.update(error_hz=abs(freq-case.frequency_hz), peak_error_px=abs(peak-case.amplitude_px),
                          signed_peak_bias_px=peak-case.amplitude_px,
                          peak_error_vs_exposure_px=abs(peak-case.truth_peak_exposed))
    return {
        "clip": f"{case.block}/{case.camera}", "split": case.block.split("-")[0], "synthetic": True,
        **asdict(case), "method": method, "exposed_peak_px": case.truth_peak_exposed,
        "success": bool(correct(case, value)), "reason": error or "", **values,
        "score_raw": None, "score": None, "selected_tracker": None, "strength": None,
        "reference_x": None, "reference_y": None, "reference_width": None, "reference_height": None,
        "decoy_fraction": None, "camera_rms_at_target_px": None, "candidate_tiles": None,
        "reference_available": None, "reference_motion_px": None, "reference_noise_px": None,
        "reference_residual_px": None, "reference_spatial_px": None, "reference_inliers": None,
        "target_inliers": None, "fit_residual_px": value["residual_rms_px"] if value else None,
    }


def trial(video, case):
    new, err = new_result(video, case)
    old, decision, old_error = old_result(video, case)
    t = np.arange(case.seconds * case.fps) / case.fps
    truth = detrend(vibration(case, t)[:, None]).ravel()
    center = np.array([*case.center, 1.])
    projected = np.array([camera_matrix(case.camera, ti) @ center for ti in t])
    camera_rms = rms(detrend((projected[:, 1] / projected[:, 2])[:, None]))
    for method in POLICIES:
        value = new.get("measurements", {}).get(method)
        automatic = method.startswith("auto")
        domain = "automatic" if automatic else "manual"
        auto_roi = new.get("selected_reference")
        region = auto_roi if automatic else case.reference
        diagnostics = new.get("diagnostics", {}).get(domain, {})
        row = base_row(case, method, value, new.get("errors", {}).get(method, err), truth)
        row.update(strength=new.get("strengths", {}).get(method), camera_rms_at_target_px=camera_rms,
                   candidate_tiles=new.get("candidate_tiles"),
                   reference_available=new.get("reference_available", {}).get(domain),
                   reference_motion_px=diagnostics.get("motion_px"), reference_noise_px=diagnostics.get("noise_px"),
                   reference_residual_px=diagnostics.get("residual_px"), reference_spatial_px=diagnostics.get("spatial_px"),
                   reference_inliers=diagnostics.get("reference_inliers"), target_inliers=new.get("target_quality"))
        if region and method != "none":
            row.update({f"reference_{key}": v for key, v in asdict(region).items()})
            row["decoy_fraction"] = decoy_coverage(region, case.decoy_regions)
        yield row

    for method, candidate in (("lk_gate", "lk_relative"), ("hybrid", decision["chosen"])):
        value = old["measurements"].get(candidate)
        errors = old["errors"]
        reason = old_error or errors.get(candidate) or "; ".join(errors.values())
        row = base_row(case, method, value, "" if value else reason, truth)
        row.update(score_raw=decision["scores"].get(candidate), selected_tracker=candidate)
        yield row


def score_features(row):
    peak = row["peak_est_px"]
    residual = row["fit_residual_px"]
    return [np.log(peak), np.log((residual + 0.001) / peak),
            row["target_inliers"], row["reference_inliers"] or 0., row["strength"]]


def score(model, row):
    if row["peak_est_px"] is None:
        return None
    if row["method"] == "weighted":
        z = (np.asarray(score_features(row)) - model["mean"]) / model["scale"]
        return float(expit(model["intercept"] + z @ model["weights"]))
    raw = logit(np.clip(row["score_raw"], 1e-6, 1-1e-6))
    return float(expit(model["intercept"] + model["slope"]*raw))


def recalibrate(rows):
    x = logit(np.clip([r["score_raw"] for r in rows], 1e-6, 1-1e-6))
    y = np.array([r["success"] for r in rows], dtype=float)

    def objective(beta):
        b, m = beta
        prediction = b + m*x
        residual = expit(prediction)-y
        loss = np.sum(np.logaddexp(0, prediction) - y*prediction) + 0.5*(m-1)**2
        return loss, np.array([residual.sum(), residual @ x + m-1])

    result = minimize(objective, [0., 1.], jac=True, bounds=[(None, None), (0.001, None)], method="L-BFGS-B")
    if not result.success:
        raise RuntimeError(result.message)
    return {"intercept": float(result.x[0]), "slope": float(result.x[1]),
            "examples": len(y), "successes": int(y.sum())}


def calibrate(rows):
    models = {}
    for method in SCORED:
        all_rows = [r for r in rows if r["method"] == method]
        valid = [r for r in all_rows if r["peak_est_px"] is not None]
        model = (fit([(score_features(r), r["success"]) for r in valid])
                 if method == "weighted" else recalibrate(valid))
        scores = sorted((score(model, r) for r in valid), reverse=True)
        k = len(all_rows)//2
        model["threshold"] = (scores[k-1]+scores[k])/2 if len(scores) > k else 0.
        model["threshold_target_coverage"] = 0.5
        model["clip_count"] = len(all_rows)
        models[method] = model
    return models


def apply_scores(rows, models):
    for row in rows:
        model = models.get(row["method"])
        if model is not None:
            row["score"] = score(model, row)


def read_rows(path):
    """Restore the typed columns needed by the statistics runner."""
    with path.open(newline="") as handle:
        result = list(csv.DictReader(handle))
    numbers = set(base_row(Case("x", 0, 0, 0, 40, "", "", "", 1, 0, 20, 0.5, "still"),
                           "none", None, "", [])).difference({
        "clip", "split", "block", "camera", "texture", "geometry", "background",
        "method", "reason", "selected_tracker", "success", "synthetic", "reference_available",
    })
    for row in result:
        for key in numbers:
            row[key] = float(row[key]) if row[key] else None
        for key in ("texture_seed", "fps", "crf", "seconds", "reference_x", "reference_y",
                    "reference_width", "reference_height", "candidate_tiles"):
            if row[key] is not None:
                row[key] = int(row[key])
        row["success"] = row["success"] == "True"
        row["reference_available"] = {"True": True, "False": False}.get(row["reference_available"])
    return result


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def write_rows(path, rows):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(split, out):
    cv2.setNumThreads(1)
    out.mkdir(parents=True, exist_ok=True)
    if split == "final":
        models = json.loads((out / "calibration.json").read_text())
    rows, timings = [], []
    with TemporaryDirectory() as root:
        path = Path(root) / "clip.mp4"
        for i, case in enumerate(cases(split)):
            render(case, path)
            rows.extend(trial(str(path), case))
            if split == "final" and i < 24:
                for name in np.random.default_rng(i + 94).permutation(list(RUNTIME)):
                    start = perf_counter()
                    if name in ("lk_gate", "hybrid"):
                        old_result(str(path), case, methods=RUNTIME[name])
                    else:
                        new_result(str(path), case, policies=RUNTIME[name])
                    timings.append({"block": case.block, "camera": case.camera, "method": name,
                                    "elapsed_ms": 1000*(perf_counter() - start)})
            if (i+1) % 16 == 0:
                print(f"{split}: {i+1} clips", flush=True)
    if split == "calibration":
        models = calibrate(rows)
        dump(out / "calibration.json", models)
    if split != "dev":
        apply_scores(rows, models)
    write_rows(out / f"{split}.csv", rows)
    if split == "final":
        write_rows(out / "runtime.csv", timings)
        from .metrics import summarize
        metadata = {"os": platform.platform(), "python": platform.python_version(), "numpy": np.__version__,
                    "opencv": cv2.__version__, "pyav": av.__version__, "scipy": scipy.__version__,
                    "opencv_threads": cv2.getNumThreads(), "synthetic": True}
        dump(out / "summary.json", {**metadata, **summarize(rows, timings, models)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["dev", "calibration", "final"])
    parser.add_argument("--out", type=Path, default=Path("results/phase2"))
    args = parser.parse_args()
    run(args.split, args.out)
