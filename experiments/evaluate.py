"""Fit reliability on synthetic development clips, then evaluate disjoint test clips."""
import argparse
import csv
from dataclasses import asdict
from itertools import product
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
from scipy.special import expit

from backend.adaptive import CANDIDATES, MODEL, features, select
from backend.spectrum import estimate
from backend.stabilizer import TrackingError
from backend.vision import METHODS, analyze
from experiments.synthetic import Case, motion, render


def cases(test):
    # Separate textures, phases, vibration parameters and frame rates across splits.
    frequencies = [1.35, 4.7, 11.4] if test else [2.3, 7.1, 10.2]
    amplitudes = [0.08, 0.4, 2.0] if test else [0.1, 0.6, 1.6]
    seeds = [101, 203] if test else [17]
    for f, a, light, noise, camera, blur, seed in product(
        frequencies, amplitudes, ["normal", "dim"], [0, 16], ["still", "shake"], [1, 7], seeds
    ):
        yield Case(f, a, light, noise, camera, seed, fps=32 if test else 30, seconds=3, blur_px=blur)
    for light, noise, camera in product(["normal", "dim"], [0, 16], ["still", "shake"]):
        yield Case(0, 0, light, noise, camera, seeds[0], fps=32 if test else 30, seconds=3)


def correct(case, value):
    return (case.amplitude_px > 0 and value is not None
            and abs(value["frequency_hz"] - case.frequency_hz) <= 0.25
            and abs(value["amplitude_px"] - case.amplitude_px) <= 0.2 * case.amplitude_px)


def fit(examples):
    """L2-regularized logistic probability of joint frequency and amplitude success."""
    x, y = map(np.asarray, zip(*examples))
    mean, scale = x.mean(0), x.std(0)
    scale[scale < 1e-8] = 1
    design = np.column_stack((np.ones(len(x)), (x - mean) / scale))

    def objective(beta):
        logits = design @ beta
        penalty = beta.copy()
        penalty[0] = 0
        loss = np.sum(np.logaddexp(0, logits) - y * logits) + 0.5 * penalty @ penalty
        return loss, design.T @ (expit(logits) - y) + penalty

    solution = minimize(objective, np.zeros(design.shape[1]), jac=True, method="BFGS")
    if not solution.success:
        raise RuntimeError(solution.message)
    return {"mean": mean.tolist(), "scale": scale.tolist(), "weights": solution.x[1:].tolist(),
            "intercept": float(solution.x[0]), "examples": len(y), "successes": int(y.sum())}


def calibrate(path):
    examples = {name: [] for name in CANDIDATES}
    for index, case in enumerate(cases(False), 1):
        render(case, path)
        result = analyze(str(path), case.target, reference=case.reference, methods=CANDIDATES)
        for method, value in result["measurements"].items():
            examples[method].append((features(value, result["reference_quality"]), correct(case, value)))
        if index % 24 == 0:
            print(f"Calibration: {index} clips", flush=True)
    model = {key: fit(data) for key, data in examples.items()}
    MODEL.write_text(json.dumps(model, indent=2) + "\n")
    return model


def row(case, index, method, value, error, elapsed=None, score=None, chosen=None):
    record = {
        "clip": index, "synthetic": True, "split": "test", **asdict(case), "method": method,
        "selected": chosen, "score": score, "error": error, "success": correct(case, value),
        "processing_fps": case.seconds * case.fps / elapsed if elapsed else None,
        "seconds_elapsed": elapsed, "estimated_hz": None, "estimated_peak_px": None,
        "frequency_error_hz": None, "peak_error_px": None, "trace_rmse_px": None,
    }
    if value is not None:
        record["estimated_hz"] = value["frequency_hz"]
        record["estimated_peak_px"] = value["amplitude_px"]
        t, truth, _ = motion(case)
        truth -= np.polyval(np.polyfit(t, truth, 1), t)
        record["trace_rmse_px"] = float(np.sqrt(np.mean((value["signal_px"] - truth)**2)))
        if case.amplitude_px:
            record["frequency_error_hz"] = abs(value["frequency_hz"] - case.frequency_hz)
            record["peak_error_px"] = abs(value["amplitude_px"] - case.amplitude_px)
    return record


def trial(case, path, index, model):
    # Independent timed passes, randomized order. No rendering or file writes in timings.
    for method in np.random.default_rng(index).permutation([*METHODS, "adaptive"]):
        adaptive = method == "adaptive"
        start = perf_counter()
        result = analyze(str(path), case.target, reference=case.reference,
                         methods=CANDIDATES if adaptive else (method,))
        decision = select(result, model) if adaptive else None
        elapsed = perf_counter() - start
        values = result["measurements"]
        if not adaptive:
            yield row(case, index, method, values.get(method), result["errors"].get(method, ""), elapsed)
            continue
        chosen = decision["chosen"]
        score = decision["scores"].get(chosen)
        value = values.get(chosen)
        error = "" if value else "Both candidates failed"
        yield row(case, index, "no_gate", value, error, score=score, chosen=chosen)
        if value and not decision["accepted"]:
            error = "Below confidence threshold"
        yield row(case, index, method, value if decision["accepted"] else None, error,
                  elapsed, score, chosen)
        # Ablation: average both signed traces without looking at their quality.
        average = None
        error = "Both candidates failed"
        if len(values) == 1:
            average = value
            error = ""
        if len(values) == 2:
            motion_px = np.mean([v["relative_px"] for v in values.values()], axis=0)
            try:
                average = estimate(result["times_s"], np.array(result["grid_s"]), motion_px)
                error = ""
            except TrackingError as exc:
                error = str(exc)
        yield row(case, index, "equal_mix", average, error)


def metrics(rows):
    valid = [r for r in rows if not r["error"]]

    def mean(field):
        return float(np.mean([r[field] for r in valid])) if valid else None

    speeds = [r["processing_fps"] for r in rows if r["processing_fps"]]
    return {
        "clips": len(rows), "estimates": len(valid), "successes": sum(r["success"] for r in rows),
        "frequency_mae_hz": mean("frequency_error_hz"), "peak_mae_px": mean("peak_error_px"),
        "mean_trace_rmse_px": mean("trace_rmse_px"),
        "median_processing_fps": float(np.median(speeds)) if speeds else None,
    }


def reliability(rows):
    """Score every available selection before gating, including stationary controls."""
    pairs = [(r["score"], r["success"]) for r in rows if r["method"] == "no_gate" and r["score"] is not None]
    scores, correct = map(np.asarray, zip(*pairs))
    bins = []
    for low in np.arange(5) / 5:
        mask = (scores >= low) & (scores < low + 0.2)
        if mask.any():
            bins.append({"lower": float(low), "count": int(mask.sum()),
                         "mean_score": float(scores[mask].mean()), "accuracy": float(correct[mask].mean())})
    return {"n": len(scores), "bins": bins, "brier": float(np.mean((scores - correct)**2)),
            "ece": sum(b["count"] * abs(b["accuracy"] - b["mean_score"]) for b in bins) / len(scores)}


def summarize(rows):
    results = {}
    for method in (*METHODS, "adaptive", "no_gate", "equal_mix"):
        selected = [r for r in rows if r["method"] == method]
        active = [r for r in selected if r["amplitude_px"]]
        nulls = [r for r in selected if not r["amplitude_px"]]
        groups = {}
        for field in ("camera", "lighting", "noise_sd", "frequency_hz", "amplitude_px", "blur_px"):
            groups[field] = {
                str(value): metrics([r for r in active if r[field] == value])
                for value in sorted({r[field] for r in active})
            }
        results[method] = {
            **metrics(active), "by": groups, "static_controls": len(nulls),
            "static_detections": sum(not r["error"] for r in nulls),
        }
    return {
        "synthetic": True, "resolution": [320, 180], "bin_hz": 1 / 3,
        "platform": platform.platform(), "python": platform.python_version(),
        "opencv": cv2.__version__, "numpy": np.__version__, "pyav": av.__version__,
        "scipy": scipy.__version__, "opencv_threads": cv2.getNumThreads(),
        "methods": results, "reliability": reliability(rows),
    }


def evaluate(path, destination, model):
    rows = []
    for index, case in enumerate(cases(True), 1):
        render(case, path)
        rows.extend(trial(case, path, index, model))
        if index % 24 == 0:
            print(f"Test: {index} clips", flush=True)
    summary = summarize(rows)
    destination.mkdir(parents=True, exist_ok=True)
    with (destination / "trials.csv").open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (destination / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    from experiments.plot import plot
    plot(summary, destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--calibrate-only", action="store_true")
    parser.add_argument("--test-only", action="store_true")
    args = parser.parse_args()
    cv2.setNumThreads(1)
    with TemporaryDirectory() as tmp:
        video = Path(tmp) / "rig.mp4"
        model = json.loads(MODEL.read_text()) if args.test_only else calibrate(video)
        if not args.calibrate_only:
            evaluate(video, args.out, model)
