"""Estimate common image translation from stationary reference features."""
import cv2
import numpy as np


class TrackingError(ValueError):
    """The video does not support a measurement with these settings."""


class Flow:
    """Track first-frame corners directly, avoiding integration drift."""

    def __init__(self, first, mask, name):
        self.first = first
        self.name = name
        self.points = cv2.goodFeaturesToTrack(
            first, mask=mask, maxCorners=48, qualityLevel=0.01, minDistance=7
        )
        if self.points is None or len(self.points) < 6:
            raise TrackingError(f"Too few {name} corners. Select a larger, textured region.")
        self.points = self.points.reshape(-1, 2)
        self.minimum = max(6, len(self.points) // 3)
        self.options = dict(winSize=(21, 21), maxLevel=2,
                            criteria=(cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 20, 0.01))

    def translation(self, gray):
        forward, valid, _ = cv2.calcOpticalFlowPyrLK(
            self.first, gray, self.points, None, **self.options
        )
        backward, returned, _ = cv2.calcOpticalFlowPyrLK(
            gray, self.first, forward, None, **self.options
        )
        keep = (valid.ravel() == 1) & (returned.ravel() == 1)
        keep &= np.linalg.norm(backward - self.points, axis=1) < 0.75
        shifts = forward[keep] - self.points[keep]
        if len(shifts) < self.minimum:
            raise TrackingError(f"Lost {self.name} features. Check texture, lighting and motion.")
        # Reject features moving differently from the dominant translation.
        distances = np.linalg.norm(shifts - np.median(shifts, axis=0), axis=1)
        inliers = distances <= max(0.5, 2.5 * np.median(distances))
        if inliers.sum() < self.minimum:
            raise TrackingError(f"Inconsistent {self.name} motion.")
        return np.median(shifts[inliers], axis=0), int(inliers.sum())


def reference_flow(first, target, reference):
    mask = np.zeros_like(first)
    if reference is not None:
        mask[reference.slices] = 255
    else:
        mask.fill(255)
        # Exclude the target and its immediate surroundings from the camera estimate.
        mask[target.padded(first.shape, 24)] = 0
    return Flow(first, mask, "background")
