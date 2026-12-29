# VibraSense AI

A local computer-vision research prototype for measuring periodic in-plane motion from video. It estimates dominant frequency in hertz and peak displacement in pixels, with an optional user-supplied scale. The experiment asks whether a quality-based choice between optical flow and phase correlation improves the accuracy of accepted estimates.

![Synthetic camera-shake sample in the dashboard](docs/dashboard.png)

**Synthetic example.** The target vibrates at 7.20 Hz with a peak amplitude of 0.65 px. Raw Lucas–Kanade tracking reports 2.202 Hz, close to the imposed camera shake. With the stationary reference subtracted, the adaptive result is 7.201 Hz and 0.654 px. The orange marker magnifies the measured motion by 8× for visibility. Plots and downloads use the original scale.

[Research report](docs/REPORT.md) · [Held-out results](results/summary.json) · [Per-clip data](results/trials.csv) · [Evaluation code](experiments/evaluate.py)

**Phase 2 research** compares fixed and reliability-weighted camera compensation on separate synthetic splits. The Phase 1 dashboard and results above are preserved. See the [Phase 2 report](docs/PHASE2_REPORT.md), [manuscript draft](docs/MANUSCRIPT.md), and [smartphone validation protocol](docs/SMARTPHONE_PROTOCOL.md).

## Results

Across 288 held-out synthetic vibration clips, **camera compensation was the largest improvement**. In the 144 camera-shake clips, raw optical flow met both tolerances on 48 clips and relative Lucas–Kanade on 136.

| Method | Joint success | Rejected | Frequency MAE (Hz) | Peak MAE (px) | Median CPU fps |
|---|---:|---:|---:|---:|---:|
| Raw LK | 164/288 | 15 | 1.4764 | 0.6422 | 394 |
| Relative LK | 246/288 | 25 | 0.0098 | 0.0094 | 299 |
| Relative phase | 183/288 | 77 | 0.0858 | 0.0487 | 371 |
| Adaptive | 243/288 | 38 | 0.0092 | 0.0081 | 283 |

The adaptive method returned fewer wrong estimates than compensated LK (7 versus 17) at the cost of 13 additional rejections. It selected LK for every accepted clip and missed three successes relative to that baseline. Errors are averages over returned estimates. Joint success counts every rejection as a failure. The [report](docs/REPORT.md) includes the ablations, controls and calibration analysis.

## Run locally

Use Python 3.14 with binary wheels for the pinned dependencies. The recorded run used macOS ARM64 and Python 3.14.6. The application uses the CPU and ships with the two synthetic videos and fitted calibration coefficients.

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open [the dashboard](http://127.0.0.1:8000/dashboard). The synthetic camera-shake clip loads and runs automatically. Choose **Fixed camera** to see a 48 fps example. Switch between adaptive, relative Lucas–Kanade, phase correlation and raw optical flow to inspect the same clip. **Experiment** shows the held-out comparison and links to the raw CSV.

For an upload:

1. Choose a browser-playable MP4 or WebM. Use a short, constant-rate clip with a textured, rigid target and a stationary background.
2. Drag a rectangle inside the target on the first frame. Select **Reference** and draw a second box on a fixed feature at similar depth. Clearing the reference uses features outside the padded target.
3. Choose the image axis. Positive Y points down and positive X points right. Leave scale blank for pixels. For millimetres, enter the known length of an in-plane ruler divided by its projected length in pixels.
4. Select **Analyze video**. Play or scrub to inspect the motion overlay. The orange marker shows 8× the signed displacement from the first frame. The plot shows the detrended signal used for the FFT.
5. Use **Download JSON** to save the estimates, tracks, timing, confidence, rejection reasons, signal and spectrum. A withheld adaptive estimate retains its candidate diagnostics and an explicit `accepted: false` flag.

Uploads are processed per request. The service limits files to 64 MiB, 1,800 frames and 2,073,600 pixels per frame. It checks presentation timestamps, rejects intervals more than 5% away from the mean, and requires at least 32 frames spanning at least one second. Video frame rate and temporal resolution are shown separately from CPU throughput.

## Architecture

```mermaid
flowchart LR
    A[Sample or upload] --> B[PyAV decode and frame timestamps]
    B --> C[Target Lucas–Kanade]
    B --> D[Target phase correlation]
    B --> E[Static reference Lucas–Kanade]
    C --> F[Subtract reference translation]
    D --> F
    E --> F
    F --> G[Signed trace, detrend, Hann FFT and sine fit]
    G --> H[Calibrated candidate scores]
    H --> I[Select or abstain]
    I --> J[Dashboard and JSON]
    C --> K[Raw flow comparison]
    K --> J
```

The selector uses two regularized logistic fits. Each estimates the probability of a frequency error within 0.25 Hz **and** a peak error within 20% on the synthetic distribution. It chooses the higher-scoring valid trace and abstains below 0.60. The score is a synthetic reliability estimate. Its transfer to real video is unmeasured.

## Reproduce

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m experiments.synthetic
python -m experiments.evaluate
```

The generator produces the two sample MP4s and their ground-truth manifest. Evaluation generates each clip in a temporary directory, fits on 152 calibration clips, writes `backend/calibration.json`, and evaluates 296 held-out clips. It saves CSV, JSON and two PNG figures in `results/`. Restart the server after refitting to refresh the cached coefficients. Use `--test-only --out tmp/recheck` to rerun with the supplied model, or `python -m experiments.plot` to redraw the figures from the checked-in summary. Encoding, floating-point and timing differences can vary by machine.

For the captioned 90-second demo, keep the server running and use a second terminal with the same environment and Google Chrome installed.

```bash
python -m playwright install ffmpeg
python -m experiments.record_demo
```

The recording is saved to `tmp/vibrasense-demo.webm`. Its timeline shows the effect of compensation, the two candidate methods and the held-out results.

## API

Interactive schema at [localhost:8000/docs](http://127.0.0.1:8000/docs). The multipart API accepts **one** of `file` or `sample`, a required target and an optional reference. Regions are integer pixel rectangles on the first frame. For example:

```bash
curl -fsS http://127.0.0.1:8000/api/analyze \
  -F sample=shake -F axis=y \
  -F 'target={"x":212,"y":122,"width":216,"height":116}' \
  -F 'reference={"x":492,"y":96,"width":104,"height":168}' \
  -o shake.json
```

The response contains the decoded sampling rate, frame times, uniform FFT grid, bin spacing, `measurements`, `errors` and `adaptive` decision. The `relative_px` array is signed displacement from frame zero. `signal_px` is the detrended, resampled trace. `spectrum_px` contains one-sided amplitudes at multiples of `bin_hz`. The optional `mm_per_px` affects displayed quantities and the `amplitude` and `residual_rms` fields. The explicitly suffixed pixel arrays retain native units.

## Scope

The model assumes one dominant oscillation, small image-plane translation and a stationary reference. Low texture, aliasing, perspective, rolling shutter, reference motion and multiple vibration modes can invalidate the estimate. The evidence covers synthetic images only. The project makes no structural safety or sensor equivalence claims.

The original YOLO weights remain available for optional first-frame object proposals. Use a separate environment for `python -m backend.detect video.mp4` with `ultralytics==8.4.265` installed. The detector is independent of the application, calibration and benchmark. It can return an empty list.

The previous tracked environment file was removed from the branch. Historical commits still contain it. Rotate any credentials previously committed there. See the [audit and methodology](docs/REPORT.md) for details.

## Reproduce Phase 2

Use the same Python 3.14 environment and install `requirements-dev.txt`. Run the following from the repository root. Each split generates and decodes clips in temporary storage. The output directory keeps Phase 1 and the checked-in Phase 2 run separate from your reproduction.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m experiments.phase2.run dev --out tmp/phase2
python -m experiments.phase2.run calibration --out tmp/phase2
python -m experiments.phase2.run final --out tmp/phase2
python -m experiments.phase2.plot --out tmp/phase2
python -m pytest -q
```

To rerun the final split with the frozen calibration, copy [calibration.json](results/phase2/calibration.json) into the new output directory and run only the last three commands. The [analysis protocol](docs/PHASE2_PROTOCOL.md) defines the splits, tolerances and comparisons. [Final CSV](results/phase2/final.csv), [summary JSON](results/phase2/summary.json) and [runtime CSV](results/phase2/runtime.csv) are included. The experimental backend entry point is `backend.compensation.analyze_compensation`, which takes a video, target ROI, optional static reference ROI and image axis. The Phase 1 web API continues to use its original estimator.
