"""Experimental Phase 3 camera compensation from a common LK observation bank."""
from dataclasses import dataclass
from time import perf_counter

import cv2
import numpy as np

from .compensation import (
    detrend,
    diagnose,
    extract_reference,
    features,
    observations,
    reference_regions,
    rms,
)
from .spectrum import estimate, sampling_grid
from .stabilizer import Flow, TrackingError
from .vision import decode

METHODS = ("none", "translation", "weighted", "affine", "homography", "local", "adaptive", "unanchored")
GLOBAL = ("global_translation", "affine", "homography")
PARAMETERS = {"global_translation": 2, "affine": 6, "homography": 8}
REPROJECTION_PX = 0.75


@dataclass(frozen=True)
class GeometryFit:
    matrix: np.ndarray
    validation_error_px: float
    heldout_fraction: float
    reference_inlier_fraction: float
    condition: float
    target_coverage: float
    score: float


def project(matrix, points):
    homogeneous = points @ matrix[:, :2].T + matrix[:, 2]
    return homogeneous[:, :2] / homogeneous[:, 2:]


def _translation(shifts):
    result = np.eye(3)
    result[:2, 2] = np.median(shifts, axis=0)
    return result


def fit_geometry(kind, points, current, valid, holdout, tile_ids, fb_error, shape, center):
    """Fit on disjoint corner indices and assess whether a global warp is usable."""
    train = valid & ~holdout
    test = valid & holdout
    min_points, min_tiles = {"global_translation": (6, 2), "affine": (9, 3),
                             "homography": (12, 4)}[kind]
    if train.sum() < min_points or test.sum() < 4:
        return None
    src, dst = points[train], current[train]
    h, w = shape
    scale = float(max(shape))
    origin = np.array([(w - 1) / 2, (h - 1) / 2])
    normalized = np.eye(3)
    normalized[:2, :2] /= scale
    normalized[:2, 2] = -origin / scale
    a = (src - origin) / scale
    b = (dst - origin) / scale
    if kind == "global_translation":
        transform = _translation(b - a)
        inliers = np.linalg.norm(project(transform, a) - b, axis=1) <= REPROJECTION_PX / scale
    elif kind == "affine":
        affine, inliers = cv2.estimateAffine2D(
            a, b, method=cv2.RANSAC, ransacReprojThreshold=REPROJECTION_PX / scale,
            maxIters=500, confidence=0.995, refineIters=10,
        )
        if affine is None:
            return None
        transform = np.vstack([affine, [0, 0, 1]])
    else:
        transform, inliers = cv2.findHomography(
            a, b, cv2.RANSAC, REPROJECTION_PX / scale, maxIters=500, confidence=0.995,
        )
        if transform is None:
            return None
    inliers = inliers.ravel().astype(bool)
    if inliers.sum() < min_points or inliers.mean() < 0.50:
        return None
    if len(np.unique(tile_ids[train][inliers])) < min_tiles:
        return None
    if not np.isfinite(transform).all() or np.linalg.det(transform) <= 1e-6:
        return None

    condition = float(np.linalg.cond(transform))
    hull = cv2.convexHull(src[inliers].astype(np.float32))
    coverage = float(cv2.contourArea(hull) / (w * h))
    corners = np.array([[0, 0], [w-1, 0], [w-1, h-1], [0, h-1]])
    boundary = (corners - origin) / scale
    denom = boundary @ transform[2, :2] + transform[2, 2]
    if condition > 12 or not (0.30 <= denom.min() and denom.max() <= 3):
        return None
    if kind != "global_translation":
        spatial_condition = np.linalg.cond(np.cov(a[inliers].T))
        if (coverage < 0.06 or spatial_condition > 30
                or cv2.pointPolygonTest(hull, tuple(center), True) < -0.04 * scale):
            return None

    warp = np.linalg.inv(normalized) @ transform @ normalized
    residual = np.linalg.norm(project(warp, points[test]) - current[test], axis=1)
    by_tile = tile_ids[test]
    tile_errors = np.array([np.median(residual[by_tile == tile]) for tile in np.unique(by_tile)])
    heldout_fraction = float(np.mean(residual <= REPROJECTION_PX))
    validation_error = float(np.median(tile_errors))
    uncertainty = float(np.median(fb_error[train][inliers]))
    complexity = PARAMETERS[kind] * (0.008 + uncertainty / np.sqrt(inliers.sum()))
    score = validation_error + 0.25 * (1 - heldout_fraction) + complexity
    return GeometryFit(warp, validation_error, heldout_fraction, float(inliers.mean()),
                       condition, coverage, float(score))


def _serial_diagnostics(fits, trace, model, anchor=None):
    return {
        "camera_rms_px": rms(detrend(trace[:, None])),
        "validation_error_px": float(np.median([f.validation_error_px for f in fits])),
        "heldout_fraction": float(np.median([f.heldout_fraction for f in fits])),
        "reference_inlier_fraction": float(np.median([f.reference_inlier_fraction for f in fits])),
        "condition": float(np.max([f.condition for f in fits])),
        "target_coverage": float(np.median([f.target_coverage for f in fits])),
        "model_counts": {model: len(fits)},
        "anchor_error_px": anchor,
    }


def _target_path(target, current, valid, warps=None):
    """Map observed target points back to first-frame image coordinates."""
    if warps is None:
        registered = current
    else:
        registered = np.array([project(np.linalg.inv(h), p) for h, p in zip(warps, current)])
    motion = registered - target
    motion[~valid] = np.nan
    return np.vstack(([0, 0], np.nanmedian(motion, axis=1)))


def _local_trace(tile_tracks, center, axis):
    """Inverse-distance average of at most three nearby robust tile translations."""
    if not tile_tracks:
        return None
    ranked = sorted(tile_tracks, key=lambda r: np.linalg.norm(
        np.array([r.region.x + r.region.width/2, r.region.y + r.region.height/2]) - center,
    ))[:3]
    distances = np.array([np.linalg.norm(
        np.array([r.region.x + r.region.width/2, r.region.y + r.region.height/2]) - center,
    ) for r in ranked])
    weights = 1 / np.maximum(distances, 1.)
    return np.average([r.shift[:, axis] for r in ranked], axis=0, weights=weights)


def _anchor_error(fits, anchor):
    if anchor is None:
        return None
    points, current, valid = anchor
    residual = []
    for f, dst, keep in zip(fits, current, valid):
        residual.extend(np.linalg.norm(project(f.matrix, points[keep]) - dst[keep], axis=1))
    return float(np.median(residual)) if residual else None


def _robust_paths(fit_kinds, tree, current, fb, valid, shape, center):
    points, heldout, tile_ids = tree
    paths = {}
    for method in fit_kinds:
        fits = []
        for dst, error, states in zip(current, fb, valid):
            fit = fit_geometry(method, points, dst, states, heldout, tile_ids, error, shape, center)
            if fit is None:
                break
            fits.append(fit)
        if len(fits) == len(current):
            paths[method] = fits
    return paths


def analyze_geometry(source, target, reference=None, axis="y", methods=METHODS):
    """Return stable signed trajectories, spectral estimates and explicit failure reasons.

    One-method calls avoid fitting unrequested baselines. The adaptive method selects a
    single model for the whole clip using held-out background tracks and an optional
    independent reference box. Source and destination coordinates are native pixels.
    """
    if axis not in ("x", "y") or not methods or not set(methods) <= set(METHODS):
        raise ValueError("Unknown axis or geometric compensation method.")
    start = perf_counter()
    axis = int(axis == "y")
    methods = tuple(dict.fromkeys(methods))
    center = np.array([target.x + target.width/2, target.y + target.height/2])
    need_global = bool(set(methods).intersection((*GLOBAL, "adaptive", "unanchored")))
    need_tiles = need_global or bool(set(methods).intersection(("weighted", "local"))) or (
        "translation" in methods and reference is None
    )
    need_manual = reference is not None and bool(set(methods).intersection(("translation", "weighted", "adaptive")))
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
        target_mask = np.zeros_like(first)
        target_mask[target.slices] = 255
        track = Flow(first, target_mask, "target")
        n_target = len(track.points)
        tiles = reference_regions(first.shape, target) if need_tiles else []
        tile_points = []
        for tile in tiles:
            pts = features(first, tile)
            if pts is not None:
                tile_points.append((tile, pts))
        manual_points = features(first, reference) if need_manual else None
        bank = [track.points] + [p for _, p in tile_points]
        if manual_points is not None:
            bank.append(manual_points)
        points = np.concatenate(bank)
        obs, residuals, statuses, times = [], [], [], [0.]
        for timestamp, gray in frames:
            if gray.shape != first.shape:
                raise TrackingError("Video dimensions changed.")
            shift, residual, valid = observations(first, gray, points, track.options)
            if valid[:n_target].sum() < track.minimum:
                raise TrackingError("Lost target features.")
            obs.append(shift)
            residuals.append(residual)
            statuses.append(valid)
            times.append(timestamp - t0)
    finally:
        frames.close()

    grid, fps, _ = sampling_grid(times)
    shifts, fb, valid = map(np.asarray, (obs, residuals, statuses))
    current = points + shifts
    tpts = points[:n_target]
    tcur, tvalid = current[:, :n_target], valid[:, :n_target]
    raw = _target_path(tpts, tcur, tvalid)[:, axis]
    target_inliers = float(tvalid.mean())
    target_fb_px = float(np.median(fb[:, :n_target][tvalid]))
    diagnostics, traces, errors = {}, {}, {}
    if "none" in methods:
        traces["none"] = raw
        diagnostics["none"] = {"camera_rms_px": 0., "model_counts": {"identity": len(raw)-1}}

    tile_tracks, tile_ids, holdout = [], [], []
    offset = n_target
    for i, (tile, pts) in enumerate(tile_points):
        sl = slice(offset, offset + len(pts))
        candidate = extract_reference(tile, shifts[:, sl], fb[:, sl], valid[:, sl], axis)
        if candidate is not None:
            tile_tracks.append(candidate)
        holdout.extend(j % 3 == 2 for j in range(len(pts)))
        tile_ids.extend([i] * len(pts))
        offset += len(pts)

    manual, anchor = None, None
    if manual_points is not None:
        manual = extract_reference(reference, shifts[:, offset:], fb[:, offset:], valid[:, offset:], axis)
        if manual is not None:
            anchor = (manual_points, current[:, offset:], valid[:, offset:])
    if reference is None and tile_tracks and set(methods).intersection(("translation", "weighted")):
        from .compensation import choose_reference
        manual = choose_reference(tile_tracks)
    if set(methods).intersection(("translation", "weighted")):
        for method in set(methods).intersection(("translation", "weighted")):
            if manual is None and method == "translation":
                errors[method] = "No valid reference track."
                continue
            quality = diagnose(manual, tile_tracks, axis) if manual is not None else None
            strength = (1. if method == "translation" else quality["weighted"]) if quality else 0.
            camera = strength * manual.shift[:, axis] if quality else np.zeros(len(raw))
            traces[method] = raw - camera
            diagnostics[method] = {**(quality or {}), "strength": strength,
                                   "camera_rms_px": rms(detrend(camera[:, None])),
                                   "model_counts": {"translation": len(raw)-1}}

    if "local" in methods:
        camera = _local_trace(tile_tracks, center, axis)
        if camera is None:
            errors["local"] = "No valid local reference tracks."
        else:
            traces["local"] = raw - camera
            diagnostics["local"] = {"camera_rms_px": rms(detrend(camera[:, None])),
                                    "model_counts": {"local": len(raw)-1}}

    if need_global:
        geom_points = points[n_target:offset]
        geom_valid = valid[:, n_target:offset].copy()
        # The manual box is an additional check, so its overlapping points never fit a warp.
        if reference is not None:
            x, y = geom_points.T
            on_anchor = ((reference.x <= x) & (x < reference.x + reference.width)
                         & (reference.y <= y) & (y < reference.y + reference.height))
            geom_valid[:, on_anchor] = False
        kind = tuple(m for m in GLOBAL if m in methods or "adaptive" in methods or "unanchored" in methods)
        tree = geom_points, np.asarray(holdout, dtype=bool), np.asarray(tile_ids)
        fits = _robust_paths(kind, tree, current[:, n_target:offset], fb[:, n_target:offset],
                             geom_valid, first.shape, center)
        corrected = {}
        for method, path in fits.items():
            warp = [f.matrix for f in path]
            motion = _target_path(tpts, tcur, tvalid, warp)[:, axis]
            anchor_error = _anchor_error(path, anchor)
            quality = _serial_diagnostics(path, raw - motion, method, anchor_error)
            corrected[method] = motion, quality, float(np.median([f.score for f in path]))
        for method in set(methods).intersection(("affine", "homography")):
            if method in corrected:
                traces[method], diagnostics[method], _ = corrected[method]
            else:
                errors[method] = "Geometric fit lacks stable, distributed consensus."
        for selection in ("adaptive", "unanchored"):
            if selection not in methods:
                continue
            viable = {key: value for key, value in corrected.items()
                      if value[1]["heldout_fraction"] >= 0.55
                      and value[1]["validation_error_px"] <= 0.60
                      and (selection == "unanchored" or value[1]["anchor_error_px"] is None
                           or value[1]["anchor_error_px"] <= 0.65)}
            if viable:
                selected = min(viable, key=lambda key: viable[key][2])
                traces[selection], diagnostics[selection], _ = viable[selected]
            else:
                errors[selection] = "No geometric model passed holdout and reference checks."

    measurements, spectral_errors = {}, {}
    for method, signal in traces.items():
        try:
            measurements[method] = estimate(times, grid, signal)
        except TrackingError as error:
            spectral_errors[method] = str(error)
    return {
        "times_s": times, "grid_s": grid.tolist(), "fps": fps, "frames": len(times),
        "elapsed_s": perf_counter() - start, "target_inliers": target_inliers,
        "target_points": n_target, "target_fb_px": target_fb_px,
        "traces_px": {m: v.tolist() for m, v in traces.items()},
        "measurements": measurements, "errors": {**errors, **spectral_errors},
        "track_errors": errors, "diagnostics": diagnostics,
    }
