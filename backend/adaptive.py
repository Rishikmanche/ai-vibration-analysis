"""Clip-level selection using two regularized, synthetic-fitted reliability models."""
from functools import lru_cache
import json
from pathlib import Path

import numpy as np
from scipy.special import expit

CANDIDATES = ("lk_relative", "phase_relative")
MODEL = Path(__file__).with_name("calibration.json")
THRESHOLD = 0.6


def features(measurement, reference_quality):
    peak = measurement["amplitude_px"]
    residual = measurement["residual_rms_px"]
    return np.array([np.log(peak), np.log((residual + 0.001) / peak),
                     measurement["tracking_quality"], reference_quality])


@lru_cache(maxsize=1)
def calibration():
    return json.loads(MODEL.read_text())


def select(result, model):
    """Choose a whole trace. Never switch trackers mid-cycle or use ground truth."""
    scores = {}
    for method in CANDIDATES:
        value = result["measurements"].get(method)
        if value is None:
            continue
        parameters = model[method]
        x = features(value, result["reference_quality"])
        z = (x - parameters["mean"]) / parameters["scale"]
        scores[method] = float(expit(parameters["intercept"] + z @ parameters["weights"]))
    chosen = max(scores, key=scores.get, default=None)
    return {"scores": scores, "chosen": chosen, "threshold": THRESHOLD,
            "accepted": chosen is not None and scores[chosen] >= THRESHOLD}
