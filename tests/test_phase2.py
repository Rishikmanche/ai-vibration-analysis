from dataclasses import replace

import cv2
import numpy as np
import pytest

from backend.compensation import analyze_compensation, reference_regions, weights
from backend.vision import Region
from experiments.phase2.metrics import paired
from experiments.phase2.run import calibrate, decoy_coverage, score
from experiments.phase2.synthetic import CAMERAS, cases, render, vibration


def test_weights_use_noise_residual_and_spatial_agreement():
    time = np.arange(120) / 40
    track = 1.4 * np.sin(2*np.pi*2.2*time)
    good = weights(track, 0.02, 0.02, 0.02)
    bad = weights(track, 0.3, 0.5, 0.8)
    assert good["binary"] == 1 and bad["binary"] == 0
    assert 0 <= bad["weighted"] < good["weighted"] <= 1
    assert bad["weighted"] < min(bad["no_spatial"], bad["no_residual"], bad["no_noise"])
    assert weights(np.zeros(120), 0.02, 0.02, 0.02)["weighted"] == 0


def test_split_blocks_and_reference_tiles():
    splits = [list(cases(split)) for split in ("dev", "calibration", "final")]
    assert [len(x) for x in splits] == [60, 144, 224]
    assert len({case.texture_seed for split in splits for case in split}) == 107
    for cases_in_split in splits:
        for i in range(0, len(cases_in_split), 4):
            group = cases_in_split[i:i+4]
            assert {c.block for c in group} == {group[0].block}
            assert tuple(c.camera for c in group) == CAMERAS
            assert all(not roi.overlaps(c.target) for c in group for roi in reference_regions((160, 256), c.target))


def test_encoded_translation_and_actual_sampling(tmp_path):
    cv2.setNumThreads(1)
    case = replace(next(iter(cases("dev"))), texture="speckle", geometry="plate", background="clean",
                   frequency_hz=6.3, amplitude_px=0.6, noise_sd=0., gain=1., crf=15,
                   camera="translation", fps=36)
    file = tmp_path / "test.mp4"
    render(case, file)
    result = analyze_compensation(str(file), case.target, case.reference)
    assert result["fps"] == pytest.approx(36)
    assert result["diagnostics"]["manual"]["motion_px"] > 0.5
    assert result["strengths"]["binary"] == 1
    assert result["measurements"]["none"]["frequency_hz"] == pytest.approx(2.15, abs=0.1)
    for method in ("full", "binary", "weighted", "auto_weighted"):
        assert result["measurements"][method]["frequency_hz"] == pytest.approx(6.3, abs=0.05)
    assert result["measurements"]["weighted"]["amplitude_px"] == pytest.approx(0.6, abs=0.07)
    assert result["selected_reference"] in reference_regions((160, 256), case.target)
    missing = analyze_compensation(str(file), case.target, policies=("none", "full", "weighted"))
    assert "No valid reference" in missing["errors"]["full"]
    assert missing["strengths"]["weighted"] == 0
    assert missing["measurements"]["weighted"] == missing["measurements"]["none"]


def test_exposure_response():
    case = replace(next(iter(cases("dev"))), frequency_hz=12.7, shutter=0.85, fps=40)
    t = np.linspace(-case.shutter/(2*case.fps), case.shutter/(2*case.fps), 5001)
    centered = np.trapezoid(vibration(case, t), t)/(t[-1]-t[0])
    assert centered == pytest.approx(vibration(case, 0)*case.truth_peak_exposed/case.amplitude_px, rel=1e-7)


def test_decoy_coverage_counts_overlapping_regions_once():
    region = Region(0, 0, 100, 60)
    decoys = (Region(0, 0, 50, 60), Region(25, 0, 50, 60), Region(120, 0, 100, 60))
    assert decoy_coverage(region, decoys) == 0.75


def test_paired_statistics_include_abstentions_as_failures():
    old = [{"clip": "a/still", "block": "a", "success": False},
           {"clip": "a/shake", "block": "a", "success": False},
           {"clip": "b/still", "block": "b", "success": True}]
    new = [dict(old[0], success=True), dict(old[1], success=True), old[2]]
    result = paired(new, old)
    assert result["wins"] == 2 and result["losses"] == 0
    assert result["delta"] == pytest.approx(2/3)
    assert result["signflip_p"] == 1


def test_calibration_scores_valid_estimates_and_preserves_legacy_ranking():
    rows = []
    for method in ("lk_gate", "hybrid", "weighted"):
        for i in range(1, 10):
            rows.append({"method": method, "score_raw": i/10, "success": i > 5, "peak_est_px": i/5,
                         "fit_residual_px": 0.1, "target_inliers": 0.9, "reference_inliers": 0.9, "strength": 0.5})
    calibrated = calibrate(rows)
    for method in ("lk_gate", "hybrid"):
        subset = [r for r in rows if r["method"] == method]
        values = [score(calibrated[method], r) for r in subset]
        assert values == sorted(values) and all(0 < v < 1 for v in values)
    assert score(calibrated["weighted"], {"method": "weighted", "peak_est_px": None}) is None
