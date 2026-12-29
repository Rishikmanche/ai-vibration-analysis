"""Sampling checks and a single-tone estimate from signed displacement."""
import numpy as np
from scipy.fft import rfft, rfftfreq

from .stabilizer import TrackingError


def sampling_grid(times):
    t = np.asarray(times, dtype=float)
    if len(t) < 32 or not np.isfinite(t).all() or t[-1] - t[0] < 1:
        raise TrackingError("Use at least 32 frames spanning one second or more.")
    intervals = np.diff(t)
    step = (t[-1] - t[0]) / (len(t) - 1)
    jitter = np.max(np.abs(intervals / step - 1))
    if jitter > 0.05:
        raise TrackingError("Frame timing varies by more than 5%. Use constant-rate video.")
    return np.linspace(0, t[-1] - t[0], len(t)), 1 / step, float(jitter)


def estimate(times, grid, displacement):
    """Return the detrended trace, one-sided amplitude spectrum and fitted peak."""
    y = np.interp(grid, times, displacement)
    y -= np.polyval(np.polyfit(grid, y, 1), grid)
    n = len(y)
    fps = (n - 1) / grid[-1]
    window = np.hanning(n)
    bins = rfftfreq(n, 1 / fps)
    magnitude = 2 * np.abs(rfft(y * window)) / window.sum()
    if n % 2 == 0:
        magnitude[-1] /= 2
    magnitude[0] = 0
    peak = int(np.argmax(magnitude))
    if peak < 2 or peak >= len(bins) - 1:
        raise TrackingError("Peak outside the usable band. Capture more cycles or increase FPS.")
    if magnitude[peak] < 0.02 or magnitude[peak] < 5 * np.median(magnitude[1:]):
        raise TrackingError("No sufficiently strong periodic motion in the selected direction.")

    # Interpolate the log spectrum around the largest bin, then fit the peak amplitude.
    left, center, right = np.log(np.maximum(magnitude[peak - 1:peak + 2], 1e-15))
    offset = 0.5 * (left - right) / (left - 2 * center + right)
    frequency = (peak + offset) * fps / n
    angle = 2 * np.pi * frequency * grid
    basis = np.column_stack((np.sin(angle), np.cos(angle), grid, np.ones(n)))
    coeffs = np.linalg.lstsq(basis, y, rcond=None)[0]
    residual = y - basis @ coeffs
    return {
        "frequency_hz": float(frequency),
        "amplitude_px": float(np.hypot(*coeffs[:2])),
        "residual_rms_px": float(np.sqrt(np.mean(residual**2))),
        "signal_px": y.tolist(),
        "spectrum_px": magnitude.tolist(),
    }
