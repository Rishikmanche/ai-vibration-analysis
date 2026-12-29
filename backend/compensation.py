"""Phase 2 research pipeline. Estimate a clip-level camera subtraction weight."""
from dataclasses import dataclass
from time import perf_counter

import cv2
import numpy as np

from .spectrum import estimate, sampling_grid
from .stabilizer import Flow, TrackingError
from .vision import Region, decode

MANUAL = ("none", "full", "binary", "weighted", "no_spatial", "no_residual", "no_noise")
AUTOMATIC = ("auto_full", "auto_weighted")
POLICIES = (*MANUAL, *AUTOMATIC)


def rms(x):
    return float(np.sqrt(np.mean(np.square(x))))


def detrend(x):
    x = np.asarray(x)
    t = np.linspace(-1, 1, len(x))
    fit = np.mean(x, axis=0) + np.outer(t, t @ x / (t @ t))
    return x - fit


@dataclass
class Reference:
    region: Region
    shift: np.ndarray
    inliers: float
    noise_px: float
    residual_px: float


def weights(trace, noise_px, residual_px, spatial_px):
    """Estimate signal/(signal + error) in the requested image axis."""
    power = rms(detrend(np.asarray(trace).reshape(-1, 1))) ** 2
    noise = noise_px ** 2
    signal = max(0.0, power - noise)
    residual = residual_px ** 2
    spatial = spatial_px ** 2
    floor = 0.015 ** 2
    error = noise + residual + spatial + floor
    return {
        "motion_px": power ** 0.5, "noise_px": noise_px, "residual_px": residual_px,
        "spatial_px": spatial_px,
        "binary": float(signal >= 4 * error),
        "weighted": signal / (signal + error),
        "no_spatial": signal / (signal + noise + residual + floor),
        "no_residual": signal / (signal + noise + spatial + floor),
        "no_noise": power / (power + residual + spatial + floor),
    }


def reference_regions(shape, target):
    """Tile the frame and exclude a buffer around the moving target."""
    h, w = shape
    ys, xs = target.padded(shape, 12)
    exclusion = Region(xs.start, ys.start, xs.stop - xs.start, ys.stop - ys.start)
    tiles = []
    for y in range(3):
        for x in range(4):
            left, right = x * w // 4 + 4, (x + 1) * w // 4 - 4
            top, bottom = y * h // 3 + 4, (y + 1) * h // 3 - 4
            region = Region(left, top, right - left, bottom - top)
            if min(region.width, region.height) >= 24 and not region.overlaps(exclusion):
                tiles.append(region)
    return tiles


def features(first, region):
    pts = cv2.goodFeaturesToTrack(first[region.slices], 16, 0.01, 6)
    if pts is None or len(pts) < 8:
        return None
    return pts.reshape(-1, 2) + np.float32([region.x, region.y])


def observations(first, gray, points, options):
    forward, valid, _ = cv2.calcOpticalFlowPyrLK(first, gray, points, None, **options)
    backward, returned, _ = cv2.calcOpticalFlowPyrLK(gray, first, forward, None, **options)
    residual = np.linalg.norm(backward - points, axis=1)
    shifts = forward - points
    keep = (valid.ravel() == 1) & (returned.ravel() == 1) & (residual < 0.75)
    return shifts, residual, keep


def extract_reference(region, shifts, residual, keep, axis):
    """Summarize a complete path and estimate noise using disjoint corner halves."""
    accepted = shifts.copy()
    accepted[~keep] = np.nan
    if (keep.sum(axis=1) < 6).any() or (keep[:, ::2].sum(axis=1) < 2).any() or (keep[:, 1::2].sum(axis=1) < 2).any():
        return None
    path = np.nanmedian(accepted, axis=1)
    split = np.nanmedian(accepted[:, ::2, axis], axis=1) - np.nanmedian(accepted[:, 1::2, axis], axis=1)
    return Reference(region, np.vstack(([0, 0], path)), float(keep.mean()),
                     rms(detrend(split[:, None])) / 2, float(np.median(residual[keep])))


def choose_reference(candidates):
    """Rank tracked tiles by agreement to the median background trajectory."""
    if not candidates:
        return None
    common = np.median([detrend(r.shift) for r in candidates], axis=0)
    return min(candidates, key=lambda r: rms(detrend(r.shift) - common)
               + r.noise_px + r.residual_px + 0.05 * (1 - r.inliers))


def diagnose(reference, neighbors, axis):
    """Use other tiles to measure disagreement without treating them as ground truth."""
    independent = [r for r in neighbors if not r.region.overlaps(reference.region)]
    if independent:
        common = np.median([detrend(r.shift[:, axis, None]) for r in independent], axis=0)
        spatial = rms(detrend(reference.shift[:, axis, None]) - common)
    else:
        spatial = 0.10
    return {**weights(reference.shift[:, axis], reference.noise_px, reference.residual_px, spatial),
            "reference_inliers": reference.inliers, "support_tiles": len(independent)}


def analyze_compensation(source, target, reference=None, axis="y", policies=POLICIES):
    """Run all requested policies on common tracks; failures remain explicit."""
    if axis not in ("x", "y") or not policies or not set(policies) <= set(POLICIES):
        raise ValueError("Unknown axis or compensation policy.")
    start = perf_counter()
    axis = int(axis == "y")
    frames = decode(source)
    try:
        initial = next(frames, None)
        if initial is None:
            raise TrackingError("No decodable frames.")
        t0, first = initial
        target.validate(first.shape)
        if reference is not None:
            reference.validate(first.shape)
            if target.overlaps(reference):
                raise TrackingError("Reference overlaps target.")
        mask = np.zeros_like(first)
        mask[target.slices] = 255
        tracker = Flow(first, mask, "target")
        tiles = reference_regions(first.shape, target) if set(policies) - {"none", "full"} else []
        regions = ([reference] if reference is not None and set(policies) & set(MANUAL[1:]) else []) + tiles
        groups = [(r, p) for r in dict.fromkeys(regions) if (p := features(first, r)) is not None]
        points = np.concatenate([p for _, p in groups]) if groups else None
        target_path, target_counts, data, times = [[0, 0]], [], [], [0.]
        for timestamp, gray in frames:
            if gray.shape != first.shape:
                raise TrackingError("Video dimensions changed.")
            times.append(timestamp - t0)
            shift, count = tracker.translation(gray)
            target_path.append(shift)
            target_counts.append(count)
            if points is not None:
                data.append(observations(first, gray, points, tracker.options))
    finally:
        frames.close()
    grid, fps, _ = sampling_grid(times)
    paths = {}
    if data:
        shifts, residuals, valid = map(np.asarray, zip(*data))
        offset = 0
        for region, pts in groups:
            sl = slice(offset, offset + len(pts))
            paths[region] = extract_reference(region, shifts[:, sl], residuals[:, sl], valid[:, sl], axis)
            offset += len(pts)
    candidates = [paths[r] for r in tiles if paths.get(r) is not None]
    automatic = choose_reference(candidates)
    manual = paths.get(reference)
    diagnostics = {}
    if manual is not None:
        diagnostics["manual"] = diagnose(manual, candidates, axis)
    if automatic is not None:
        diagnostics["automatic"] = diagnose(automatic, candidates, axis)
    raw = np.asarray(target_path)[:, axis]
    measurements, errors, strengths = {}, {}, {}
    for policy in policies:
        auto = policy.startswith("auto")
        ref = automatic if auto else manual
        quality = diagnostics.get("automatic" if auto else "manual")
        if policy == "none":
            strength = 0.
        elif policy in ("full", "auto_full"):
            if ref is None:
                errors[policy] = "No valid reference track."
                continue
            strength = 1.
        else:
            strength = quality[policy.removeprefix("auto_")] if quality else 0.
        strengths[policy] = strength
        try:
            trajectory = raw if strength == 0 else raw - strength * ref.shift[:, axis]
            values = estimate(times, grid, trajectory)
            measurements[policy] = {**values, "relative_px": trajectory.tolist()}
        except TrackingError as error:
            errors[policy] = str(error)
    return {"measurements": measurements, "errors": errors, "strengths": strengths,
            "diagnostics": diagnostics, "selected_reference": automatic.region if automatic else None,
            "reference_available": {"manual": manual is not None, "automatic": automatic is not None},
            "candidate_tiles": len(candidates), "target_quality": float(np.median(target_counts) / len(tracker.points)),
            "fps": fps, "frames": len(times), "elapsed_s": perf_counter() - start}
