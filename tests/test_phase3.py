from dataclasses import replace

import cv2
import numpy as np
import pytest

from backend.geometry import analyze_geometry, fit_geometry, project
from experiments.phase3.evaluate import evidence, null_rank_p, tone
from experiments.phase3.synthetic import CAMERAS, cases, render


def test_held_out_tracks_do_not_affect_fit():
    points = np.array([(x, y) for x in (20, 80, 150, 230) for y in (15, 40, 95, 140)], np.float32)
    tiles = np.repeat(np.arange(4), 4)
    test = np.arange(len(points)) % 4 == 1
    matrix = np.array([[1, -.023, 3], [.023, 1, -1], [0, 0, 1]])
    measured = project(matrix, points)
    args = [np.ones(len(points), bool), test, tiles, np.zeros(len(points)), (160, 256), (125., 80.)]
    fit = fit_geometry("affine", points, measured, *args)
    assert fit is not None
    assert project(fit.matrix, points) == pytest.approx(measured, abs=1e-4)
    measured[test] += 4
    other = fit_geometry("affine", points, measured, *args)
    assert other.matrix == pytest.approx(fit.matrix)
    assert other.heldout_fraction == 0
    assert other.score > fit.score


def test_degenerate_reference_and_missing_support():
    points = np.column_stack([np.arange(20) * 6, np.full(20, 70)]).astype(np.float32)
    holdout = np.arange(20) % 4 == 0
    for method in ("homography", "affine"):
        assert fit_geometry(method, points, points, np.ones(20, bool), holdout, np.arange(20),
                            np.zeros(20), (160, 256), (110., 80.)) is None


def test_null_rank_includes_ties_and_whole_block_max():
    assert null_rank_p(4., [1., 4., 5.]) == 0.75
    assert null_rank_p(5., [0.] * 24) == 0.04
    assert null_rank_p(0., [0.] * 24) == 1.


def test_signed_tone_and_coherence():
    time = np.arange(96)/32.
    x = .4*np.sin(2*np.pi*4.2*time)
    candidate = tone(time, x)
    assert candidate["frequency_hz"] == pytest.approx(4.2, abs=.015)
    assert candidate["amplitude_px"] == pytest.approx(.4, abs=.01)
    assert candidate["coherence"] > .99
    assert evidence(candidate, 1.) < evidence(candidate, .01)
    reversed_phase = tone(time, np.r_[x[:48], -x[48:]])
    assert evidence(reversed_phase) < evidence(candidate)
    assert evidence(tone(time, np.zeros(96))) == 0.


def test_disjoint_blocks_and_stationary_controls():
    splits = [list(cases(split)) for split in ("development", "calibration", "final")]
    assert [len(s) for s in splits] == [45, 180, 195]
    assert len({c.texture_seed for split in splits for c in split}) == 84
    for split in splits:
        for i in range(0, len(split), 5):
            block = split[i:i+5]
            assert len({c.block for c in block}) == 1
            assert tuple(c.camera for c in block) == CAMERAS
            assert len({c.frequency_hz for c in block}) == 1


def test_encoded_rotation_at_target(tmp_path):
    cv2.setNumThreads(1)
    case = replace(next(cases("development")), camera="rotation", texture="speckle",
                   background="clean", amplitude_px=.6, frequency_hz=4.4, noise_sd=0., crf=15)
    video = tmp_path / "rotation.mp4"
    render(case, video)
    result = analyze_geometry(str(video), case.target, case.reference)
    assert result["fps"] == pytest.approx(32)
    assert result["measurements"]["none"]["frequency_hz"] == pytest.approx(1.61, abs=.1)
    for method in ("affine", "homography", "adaptive"):
        est = result["measurements"][method]
        assert est["frequency_hz"] == pytest.approx(4.4, abs=.05)
        assert est["amplitude_px"] == pytest.approx(.6, abs=.1)
        assert result["diagnostics"][method]["validation_error_px"] < .25
    assert result["diagnostics"]["adaptive"]["anchor_error_px"] < .3
    assert result["traces_px"]["adaptive"][0] == 0.


def test_frozen_summary_and_null_gate():
    import csv
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "results" / "phase3"
    summary = json.loads((path / "summary.json").read_text())
    model = json.loads((path / "calibration.json").read_text())["adaptive_gated"]
    with (path / "final.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 195 * len(summary["methods"])
    for method, counts in summary["methods"].items():
        trials = [row for row in rows if row["method"] == method]
        assert len({r["clip"] for r in trials}) == 195
        assert sum(r["success"] == "True" for r in trials) == counts["successes"]
        assert sum(r["accepted"] == "True" and float(r["amplitude_px"]) == 0 for r in trials) == counts["false_detections"]
    for trial in rows:
        if trial["method"] != "adaptive_gated" or not trial["statistic"]:
            continue
        p = null_rank_p(float(trial["statistic"]), model["null_maxima"])
        assert (p <= model["alpha"]) == (trial["accepted"] == "True")


def test_sensor_frequency_uses_hammer_window_and_y_axis():
    from experiments.phase3.real import sensor_frequency

    t = np.arange(3000) / 200
    samples = np.zeros((len(t), 14))
    samples[:, 0] = t
    samples[500, -1] = 1
    samples[:, 1:12:2] = np.sin(2*np.pi*7*t)[:, None]
    samples[500:, 2:13:2] = np.sin(2*np.pi*3.5*t[500:])[:, None]
    assert sensor_frequency(samples) == pytest.approx((2.5, 3.5))
