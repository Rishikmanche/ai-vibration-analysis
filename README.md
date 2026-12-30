# VibraSense AI

VibraSense is a CPU-only research prototype for measuring periodic in-plane motion from video. It estimates frequency in hertz and peak displacement in pixels, with an optional physical scale. The research question is how to distinguish a vibrating target from motion introduced by the camera or the background.

**Rishik Manche · Independent research**

[Manuscript PDF](output/pdf/vibrasense.pdf) · [LaTeX source](paper/vibrasense.tex) · [Phase 3 report](docs/PHASE3_REPORT.md) · [Dataset provenance](docs/PHASE3_DATASETS.md) · [Portfolio summary](docs/KAUST_SUMMARY.md) · [Publication assessment](docs/PUBLICATION_READINESS.md)

## Phase 3 findings

The final synthetic test covered 135 vibrating clips and 60 stationary controls from 39 held-out scene blocks. Success required frequency error within 0.25 Hz and peak amplitude error within 20%. Rejections counted as failures.

| Method | Correct / 135 | Returns / 135 | False returns / 60 |
|---|---:|---:|---:|
| No compensation | 36 | 126 | 48 |
| Manual translation | 61 | 122 | 35 |
| Reliability weighting | 57 | 124 | 35 |
| Affine | 26 | 57 | 4 |
| Homography | 41 | 96 | 12 |
| Local interpolation | 46 | 125 | 33 |
| Adaptive geometry | 44 | 91 | 11 |
| Adaptive scan, ungated | 48 | 102 | 32 |
| Adaptive scan, gated | 8 | 8 | 0 |

The selector recovered nine rotation cases that manual translation missed. It also rejected all 30 vibrating clips with insufficient background texture. The paired difference against homography was +2.2 percentage points (95% interval 0.0 to +5.9, p = 0.50).

The stationary-control gate removed 32 false returns at the cost of 40 correct estimates. All eight accepted estimates came from just three scenes at 1.4 px. At 0.08 px it rejected all 45 clips. The exact 95% interval for the false-alarm rate across stationary blocks was 0–26.5%. See the [risk–coverage curves](results/phase3/reliability.png) and [paired data](results/phase3/final.csv).

![Synthetic benchmark outcomes](results/phase3/outcomes.png)

## Physical recordings

On two public CAMELOT impact tests, reference-subtracted Lucas–Kanade estimated **2.9969 and 3.8776 Hz** against accelerometer peaks of **3.0125 and 3.8750 Hz**. Both differences were below 0.016 Hz. The Phase 3 gate rejected both clips. These ten-second comparisons use the strongest directional sensor line and have a nominal Fourier spacing of 0.1 Hz. [CAMELOT dataset](https://doi.org/10.5281/zenodo.10412857) · [All estimates and rejections](results/phase3/real-frequency.csv)

The original estimator rejected a separate 2,596-frame shaker recording at its frame limit. Its timing also exceeded the allowed variation. An independent scale diagnostic on that video gave 0.04950 Hz against 0.05045 Hz in the position log. This out-of-plane test uses irregular timestamps and a different measurement model. Both comparisons cover frequency only. [Shaker dataset](https://doi.org/10.5281/zenodo.21400638) · [Timing and diagnostic results](results/phase3/real-shaker.json)

## Dashboard

![Synthetic camera-shake sample in the dashboard](docs/dashboard.png)

**Synthetic example.** The target vibrates at 7.20 Hz with a peak amplitude of 0.65 px. Raw Lucas–Kanade tracking reports 2.202 Hz, close to the imposed camera shake. With the stationary reference subtracted, the adaptive result is 7.201 Hz and 0.654 px. The orange marker magnifies the measured motion by 8× for visibility. Plots and downloads use the original scale.

[Research report](docs/REPORT.md) · [Held-out results](results/summary.json) · [Per-clip data](results/trials.csv) · [Evaluation code](experiments/evaluate.py)

**Phase 2 research** compares fixed and reliability-weighted camera compensation on separate synthetic splits. The Phase 1 dashboard and results above are preserved. See the [Phase 2 report](docs/PHASE2_REPORT.md), [manuscript draft](docs/MANUSCRIPT.md), and [smartphone validation protocol](docs/SMARTPHONE_PROTOCOL.md).

## Phase 1 results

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

The interactive dashboard runs the Phase 1 estimator. The research scripts run the later comparisons from the same decoder and tracking primitives.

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
    B --> L[Phase 3 background tracks]
    L --> M[Robust camera model and holdout checks]
    M --> N[Inverse warp at target points]
    N --> O[Signed trace and spectral scan]
    O --> P[Stationary-control gate]
    P --> Q[Trial tables and confidence curves]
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

The model assumes one dominant oscillation, small image-plane translation and a stationary reference. Low texture, aliasing, perspective, rolling shutter, reference motion and multiple vibration modes can invalidate the estimate. The controlled accuracy benchmarks use synthetic images. The physical checks cover three public recordings and cannot establish field accuracy or sensor equivalence.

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

## Phase 3 reproduction

Use Python 3.14 and install `requirements-dev.txt`. The [protocol](docs/PHASE3_PROTOCOL.md) records the split seeds and criteria. All three runs generate their own H.264 clips in temporary storage. Use a fresh output directory to preserve the checked-in trials.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m experiments.phase3.evaluate development --out tmp/phase3
python -m experiments.phase3.evaluate calibration --out tmp/phase3
python -m experiments.phase3.evaluate final --out tmp/phase3
python -m experiments.phase3.plot --out tmp/phase3
python -m pytest -q
```

For a reproduction with the frozen detector, copy `results/phase3/calibration.json` into `tmp/phase3/` and run the last three commands. The [summary JSON](results/phase3/summary.json) includes block intervals, per-condition results, failure categories and risk curves. The [runtime table](results/phase3/runtime.csv) contains independently timed passes.

The public-data adapters use range requests and verify file sizes and CRCs on the named members. The three recordings and sensor files require about 1.3 GB of working space plus temporary analysis files. Download and evaluation use a separate output directory.

```bash
python -m experiments.phase3.download
python -m experiments.phase3.real camelot
python -m experiments.phase3.real shaker
```

The [data notes](docs/PHASE3_DATASETS.md) describe the independent sensor channels, camera conditions, license and limits of each comparison. Both sources are CC BY 4.0. Credit the original investigators when using the data.

Build the manuscript with Tectonic from the repository root.

```bash
mkdir -p output/pdf
tectonic --untrusted -o output/pdf paper/vibrasense.tex
```

## CPU container

The Docker build uses the root requirements, sample videos, dashboard and original benchmark assets. The [Linux workflow](.github/workflows/research-tests.yml) tests the Python suite, API and container. Use a local loopback binding for the demo.

```bash
docker build -t vibrasense .
docker run --rm -p 127.0.0.1:8000:8000 vibrasense
```

The app accepts the deployment port through `PORT`. The Phase 3 reference gate is specific to the synthetic calibration distribution. Strong background movement, restricted texture, variable frame timing and out-of-plane motion can defeat the assumptions. The physical experiments assess frequency agreement under the published recording conditions. A calibrated physical displacement comparison requires additional measurements.
