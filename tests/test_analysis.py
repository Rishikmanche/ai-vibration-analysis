import json
import sys

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.adaptive import calibration, select
from backend.main import MANIFEST, SAMPLES, app
from backend.spectrum import estimate, sampling_grid
from backend.stabilizer import TrackingError
from experiments.evaluate import cases
from experiments.synthetic import Case, render

client = TestClient(app)


def fields(name="shake"):
    sample = MANIFEST[name]
    return {"sample": name, "target": json.dumps(sample["target"]),
            "reference": json.dumps(sample["reference"])}


def test_cpu_startup():
    assert client.get("/api/health").json() == {"status": "ok", "device": "cpu"}
    assert not {"torch", "ultralytics", "supabase"}.intersection(sys.modules)
    assert client.get("/dashboard").status_code == 200


@pytest.mark.parametrize("name", ["shake", "steady"])
def test_sample(name):
    result = client.post("/api/analyze", data=fields(name)).json()
    truth = MANIFEST[name]
    assert result["fps"] == pytest.approx(truth["fps"])
    assert result["unit"] == "px"
    assert result["synthetic"] and result["ground_truth"] == truth
    assert result["adaptive"]["accepted"]
    value = result["measurements"][result["adaptive"]["chosen"]]
    assert value["frequency_hz"] == pytest.approx(truth["frequency_hz"], abs=0.02)
    assert value["amplitude"] == pytest.approx(truth["amplitude_px"], rel=0.05)
    assert value["relative_px"][0] == 0
    assert len(value["signal_px"]) == result["frames"]
    if name == "shake":
        assert result["measurements"]["lk_raw"]["frequency_hz"] == pytest.approx(2.2, abs=0.02)
        assert result["measurements"]["phase_relative"]["frequency_hz"] == pytest.approx(7.2, abs=0.02)


def test_upload_with_scale():
    body = fields("steady")
    del body["sample"]
    body["mm_per_px"] = 0.125
    with (SAMPLES / "steady.mp4").open("rb") as file:
        result = client.post("/api/analyze", data=body, files={"file": file}).json()
    assert result["unit"] == "mm"
    assert result["ground_truth"] is None and not result["synthetic"]
    for value in result["measurements"].values():
        assert value["amplitude"] == pytest.approx(value["amplitude_px"] * 0.125)


@pytest.mark.parametrize("override", [
    {"target": "[]"}, {"target": '{"x":0,"y":0,"width":4000,"height":100}'},
    {"target": fields()["reference"]}, {"axis": "z"}, {"mm_per_px": -1}, {"mm_per_px": "nan"},
])
def test_invalid_input(override):
    assert client.post("/api/analyze", data={**fields(), **override}).status_code == 422


def test_corrupt_video():
    assert client.post("/api/analyze", data={"target": fields()["target"]},
                       files={"file": ("bad.mp4", b"not video")}).status_code == 422


def test_static_video_has_no_vibration_estimate(tmp_path):
    case = Case(0, 0, seconds=2)
    video = tmp_path / "static.mp4"
    render(case, video)
    with video.open("rb") as file:
        result = client.post("/api/analyze", data={"target": json.dumps(vars(case.target))},
                             files={"file": file}).json()
    assert not result["measurements"]
    assert not result["adaptive"]["accepted"]
    assert result["errors"]


def test_irregular_sampling():
    times = np.arange(100) / 40
    times[50:] += 0.05
    with pytest.raises(TrackingError, match="timing"):
        sampling_grid(times)


def test_detrended_subpixel_signal():
    t = np.arange(200) / 40
    y = 0.13 * np.sin(2 * np.pi * 3.74 * t) + 0.1 * t
    grid, _, _ = sampling_grid(t)
    value = estimate(t, grid, y)
    assert value["frequency_hz"] == pytest.approx(3.74, abs=0.01)
    assert value["amplitude_px"] == pytest.approx(0.13, abs=0.005)


def test_adaptive_abstains_on_low_score():
    value = {"amplitude_px": 0.03, "residual_rms_px": 0.8, "tracking_quality": 0.95}
    result = {"reference_quality": 0.95, "measurements": {"lk_relative": value}}
    decision = select(result, calibration())
    assert not decision["accepted"]
    assert decision["scores"]["lk_relative"] < decision["threshold"]


def test_splits_are_disjoint():
    train, test = list(cases(False)), list(cases(True))
    assert len(train) == 152 and len(test) == 296
    assert {x.seed for x in train}.isdisjoint(x.seed for x in test)
    assert {x.frequency_hz for x in train if x.amplitude_px}.isdisjoint(x.frequency_hz for x in test)
