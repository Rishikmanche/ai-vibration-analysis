"""CPU video measurement. All image coordinates use the decoded frame's native pixels."""
from dataclasses import dataclass
from time import perf_counter

import av
import cv2
import numpy as np

from .spectrum import estimate, sampling_grid
from .stabilizer import Flow, TrackingError, reference_flow

METHODS = ("lk_raw", "lk_relative", "phase_relative")
MAX_FRAMES = 1800
MAX_PIXELS = 1920 * 1080


@dataclass(frozen=True)
class Region:
    x: int
    y: int
    width: int
    height: int

    @property
    def slices(self):
        return np.s_[self.y:self.y + self.height, self.x:self.x + self.width]

    def padded(self, shape, margin):
        return np.s_[max(0, self.y - margin):min(shape[0], self.y + self.height + margin),
                     max(0, self.x - margin):min(shape[1], self.x + self.width + margin)]

    def validate(self, shape):
        if min(self.width, self.height) < 24:
            raise TrackingError("Regions must be at least 24 × 24 pixels.")
        if (min(self.x, self.y) < 0 or self.x + self.width > shape[1]
                or self.y + self.height > shape[0]):
            raise TrackingError("Region outside the decoded image.")

    def overlaps(self, other):
        return (self.x < other.x + other.width and other.x < self.x + self.width
                and self.y < other.y + other.height and other.y < self.y + self.height)


class Phase:
    """Windowed phase correlation against the first target crop."""

    def __init__(self, first, roi):
        self.roi = roi
        self.patch = self.crop(first)
        if self.patch.std() < 3:
            raise TrackingError("Target has too little contrast.")
        self.window = cv2.createHanningWindow((roi.width, roi.height), cv2.CV_32F)

    def crop(self, gray):
        patch = gray[self.roi.slices].astype(np.float32)
        return patch - patch.mean()

    def translation(self, gray):
        # OpenCV can apply the window in place. Keep the reference immutable.
        shift, response = cv2.phaseCorrelate(self.patch.copy(), self.crop(gray), self.window)
        if not np.isfinite(shift).all() or not np.isfinite(response) or response < 0.1:
            raise TrackingError("Weak phase correlation.")
        if np.max(np.abs(shift)) > min(self.patch.shape) / 4:
            raise TrackingError("Phase shift is too large for this region.")
        return shift, float(response)


def decode(source):
    """Use presentation times, including the stream time base. Never assume 30 Hz."""
    try:
        with av.open(source, mode="r") as video:
            if not video.streams.video:
                raise TrackingError("No video stream found.")
            stream = video.streams.video[0]
            stream.codec_context.thread_count = 1
            if stream.codec_context.width * stream.codec_context.height > MAX_PIXELS:
                raise TrackingError("Video exceeds the 2,073,600 pixel limit.")
            for i, frame in enumerate(video.decode(stream)):
                if i >= MAX_FRAMES:
                    raise TrackingError("Video exceeds the 1,800 frame limit.")
                if frame.pts is None or frame.time_base is None or frame.is_corrupt:
                    raise TrackingError("Missing presentation timestamp or corrupt frame.")
                if frame.width * frame.height > MAX_PIXELS:
                    raise TrackingError("Video exceeds the pixel limit.")
                if frame.rotation % 90:
                    raise TrackingError("Use a video with a multiple of 90° rotation.")
                gray = frame.to_ndarray(format="gray")
                if frame.rotation:
                    gray = np.rot90(gray, frame.rotation // 90).copy()
                yield float(frame.pts * frame.time_base), gray
    except (av.FFmpegError, EOFError, OSError) as error:
        raise TrackingError("Cannot decode the video. Check its container and codec.") from error


def analyze(source, roi, axis="y", reference=None, methods=METHODS):
    """Decode once for the dashboard. The benchmark calls this once per method."""
    start = perf_counter()
    frames = decode(source)
    initial = next(frames, None)
    if initial is None:
        raise TrackingError("No decodable frames.")
    t0, first = initial
    roi.validate(first.shape)
    if reference is not None:
        reference.validate(first.shape)
        if roi.overlaps(reference):
            raise TrackingError("Target and reference must be separate.")
    if axis not in ("x", "y") or not methods or not set(methods) <= set(METHODS):
        raise TrackingError("Invalid axis or tracking method.")

    # Raw and compensated LK share the same target measurements.
    groups = {
        "target": [m for m in methods if m.startswith("lk")],
        "camera": [m for m in methods if m.endswith("relative")],
        "phase": [m for m in methods if m.startswith("phase")],
    }
    errors = {}
    trackers = {}
    shifts = {}
    counts = {}
    for name, affected in groups.items():
        if not affected:
            continue
        try:
            if name == "camera":
                tracker = reference_flow(first, roi, reference)
            elif name == "phase":
                tracker = Phase(first, roi)
            else:
                mask = np.zeros_like(first)
                mask[roi.slices] = 255
                tracker = Flow(first, mask, "target")
            trackers[name] = tracker
            shifts[name] = [[0., 0.]]
            counts[name] = []
        except TrackingError as error:
            errors.update(dict.fromkeys(affected, str(error)))

    times = [0.]
    for timestamp, gray in frames:
        if gray.shape != first.shape:
            raise TrackingError("Video dimensions changed during playback.")
        times.append(timestamp - t0)
        for name, tracker in trackers.items():
            if all(m in errors for m in groups[name]):
                continue
            try:
                shift, count = tracker.translation(gray)
                shifts[name].append(shift)
                counts[name].append(count)
            except TrackingError as error:
                for method in groups[name]:
                    errors.setdefault(method, f"Frame {len(times)}: {error}")

    grid, fps, jitter = sampling_grid(times)
    measurements = {}
    for method in methods:
        if method in errors:
            continue
        key = "target" if method.startswith("lk") else "phase"
        motion = np.asarray(shifts[key])
        if method.endswith("relative"):
            motion = motion - np.asarray(shifts["camera"])
        try:
            measurements[method] = estimate(times, grid, motion[:, int(axis == "y")])
            measurements[method]["relative_px"] = motion[:, int(axis == "y")].tolist()
            quality = np.median(counts[key])
            if key == "target":
                quality /= len(trackers[key].points)
            measurements[method]["tracking_quality"] = float(quality)
        except TrackingError as error:
            errors[method] = str(error)

    elapsed = perf_counter() - start
    return {
        "width": first.shape[1], "height": first.shape[0], "frames": len(times),
        "fps": fps, "max_interval_jitter": jitter, "bin_hz": fps / len(times),
        "times_s": times, "grid_s": grid.tolist(), "axis": axis,
        "elapsed_s": elapsed, "processing_fps": len(times) / elapsed,
        "measurements": measurements, "errors": errors,
        "tracks": {name: np.asarray(path).tolist() for name, path in shifts.items()
                   if len(path) == len(times)},
        "corners": {name: tracker.points.tolist() for name, tracker in trackers.items()
                    if isinstance(tracker, Flow)},
        "min_inliers": {name: min(v) for name, v in counts.items() if v and name != "phase"},
        "reference_quality": (float(np.median(counts["camera"]) / len(trackers["camera"].points))
                              if counts.get("camera") else None),
    }
