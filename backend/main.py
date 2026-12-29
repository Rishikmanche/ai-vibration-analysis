"""Local, stateless video analysis API and dashboard."""
from pathlib import Path
import json
from typing import Annotated, Literal

import cv2
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import TypeAdapter, ValidationError

from .adaptive import calibration, select
from .vision import Region, TrackingError, analyze

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
SAMPLES = FRONTEND / "samples"
MANIFEST = json.loads((SAMPLES / "manifest.json").read_text())
MAX_UPLOAD = 64 * 1024 * 1024
REGION = TypeAdapter(Region)
cv2.setNumThreads(1)

app = FastAPI(title="VibraSense AI", version="2.0.0")
for folder in ("css", "js", "samples"):
    app.mount(f"/{folder}", StaticFiles(directory=FRONTEND / folder), name=folder)
app.mount("/results", StaticFiles(directory=ROOT / "results"), name="results")


@app.get("/", include_in_schema=False)
@app.get("/dashboard", include_in_schema=False)
def dashboard():
    return FileResponse(FRONTEND / "dashboard.html")


@app.get("/api/health")
def health():
    return {"status": "ok", "device": "cpu"}


@app.get("/api/benchmark")
def benchmark():
    return FileResponse(ROOT / "results" / "summary.json")


@app.get("/api/trials")
def trials():
    return FileResponse(ROOT / "results" / "trials.csv", filename="vibrasense-synthetic.csv")


def parse_region(value):
    try:
        return REGION.validate_json(value, strict=True)
    except ValidationError as error:
        raise HTTPException(422, "Use integer x, y, width and height for each region.") from error


@app.post("/api/analyze")
def measure(
    target: Annotated[str, Form(description="JSON object with x, y, width, height in pixels")],
    reference: Annotated[str | None, Form()] = None,
    axis: Annotated[Literal["x", "y"], Form()] = "y",
    mm_per_px: Annotated[float | None, Form(gt=0, le=1e6, allow_inf_nan=False)] = None,
    sample: Annotated[str | None, Form()] = None,
    file: Annotated[UploadFile | None, File()] = None,
):
    if (sample is None) == (file is None):
        raise HTTPException(422, "Select one sample or upload one video.")
    if file is not None:
        if not file.size or file.size > MAX_UPLOAD:
            raise HTTPException(413, "Upload a nonempty video of at most 64 MiB.")
        source = file.file
        truth = None
    else:
        if sample not in MANIFEST:
            raise HTTPException(404, "Unknown synthetic sample.")
        source = str(SAMPLES / f"{sample}.mp4")
        truth = MANIFEST[sample]

    roi = parse_region(target)
    ref = parse_region(reference) if reference else None
    if truth and (axis != "y" or roi != Region(**truth["target"])):
        truth = None
    try:
        result = analyze(source, roi, axis, ref)
    except TrackingError as error:
        raise HTTPException(422, str(error)) from error

    result.update(target=roi, reference=ref, ground_truth=truth,
                  synthetic=sample is not None, sample=sample,
                  unit="mm" if mm_per_px else "px", mm_per_px=mm_per_px)
    result["adaptive"] = select(result, calibration())
    scale = mm_per_px or 1
    for value in result["measurements"].values():
        value["amplitude"] = value["amplitude_px"] * scale
        value["residual_rms"] = value["residual_rms_px"] * scale
    return result


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
