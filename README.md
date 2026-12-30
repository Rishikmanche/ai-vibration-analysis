# VibraSense AI
### Can a camera distinguish true vibration from camera shake?

**Computer vision research prototype · CPU-only · Rishik Manche**

[Read the research paper (PDF)](output/pdf/vibrasense.pdf) · [Research portfolio summary](docs/KAUST_SUMMARY.md) · [Run the demo](#run-locally) · [Full experimental results](#research-results) · [Verified Linux CI](https://github.com/Rishikmanche/ai-vibration-analysis/actions/runs/52753645266)

## Abstract

A camera can appear to see vibration even when the observed object is stationary, simply because the camera itself moves. VibraSense investigates how to separate those two sources of motion using only video. It tracks image features, estimates camera movement from a reference region, and computes the vibration frequency and displacement from the corrected motion signal. Three experimental studies compare simple tracking, reliability-weighted compensation and adaptive geometric models, using held-out synthetic videos and limited checks against public recordings with independent sensors.

**Key insight:** camera compensation greatly improved estimation in controlled translation experiments, but sophisticated geometric models and confidence gates can miss genuine vibrations. The project reports both improvements and failures rather than equating high confidence with accuracy.

## The problem, in 30 seconds

Imagine filming a vibrating beam with a handheld camera. Motion in the video has two components: the beam's movement and the camera's movement. A conventional tracker can mistake the latter for a structural vibration.

VibraSense addresses this by:

1. Tracking a selected target and a stationary reference.
2. Estimating and subtracting apparent camera motion.
3. Converting the signed displacement trajectory into a frequency spectrum.
4. Reporting a frequency, peak displacement and explicit tracking or reliability failures.

The application reports displacement in **pixels** unless a physical scale is supplied. It does not certify structural safety or claim to replace calibrated sensors.

## Working demonstration

![VibraSense dashboard showing a synthetic camera-shake clip, tracked displacement and frequency spectrum](docs/dashboard.png)

In this synthetic example, the known target frequency is **7.20 Hz** and the peak displacement is **0.65 px**. Uncorrected optical flow instead reports **2.202 Hz**, close to the imposed camera motion. After reference compensation, the estimator reports **7.201 Hz and 0.654 px**.

The orange tracking marker exaggerates displacement by 8× **for visualization only**; the plots and exported numerical values use the original scale.

The dashboard supports video uploads, target/reference region selection, sampling-rate checks, video playback, measured displacement, FFT plots, comparison of tracking methods and downloadable JSON results. It includes two explicitly labeled synthetic samples and works on a CPU without a webcam, cloud account, paid API or mandatory deep-learning model. The interactive dashboard uses the Phase 1 estimator; later experiments are separate research scripts.

[Camera-shake input sample](frontend/samples/shake.mp4) · [Fixed-camera input sample](frontend/samples/steady.mp4) · [Local setup and recording instructions](#run-locally)

## Research results

### At a glance

| Finding | Verified experimental result |
|---|---|
| Camera shake compensation (Phase 1) | Correct estimates increased from **48/144 (33.3%) to 136/144 (94.4%)** on controlled synthetic camera-shake clips. |
| Weighted subtraction (Phase 2) | On 133 clips where both methods returned estimates, peak displacement MAE decreased from **0.725 px to 0.449 px**; overall success improvement was inconclusive. |
| Adaptive geometry (Phase 3) | False returns decreased from **35/60 to 11/60 (68.6% fewer)** on synthetic stationary controls, but moving-clip success also decreased from 61/135 to 44/135. |
| Independent sensor comparison | Compensated Lucas–Kanade differed from accelerometer peak frequencies by **0.01564 Hz and 0.00256 Hz** in two public laboratory recordings. |
| Research software | **31 tests passed** in verified Ubuntu CI, including live API and Docker smoke checks. |

These are separate experiments with different conditions and denominators. They are not a single aggregate accuracy score.

### Study 1 — Does reference compensation improve measurement?

**288 held-out vibrating synthetic clips**, including 144 with camera shake, plus eight stationary controls. A successful estimate meets both a frequency error of at most 0.25 Hz and a peak-amplitude error of at most 20%. Rejections count as failures; MAE is calculated only for returned estimates.

| Method | Correct / 288 | Rejected | Frequency MAE (Hz) | Peak MAE (px) |
|---|---:|---:|---:|---:|
| Raw Lucas–Kanade | 164 (56.9%) | 15 | 1.4764 | 0.6422 |
| Reference-compensated LK | **246 (85.4%)** | 25 | 0.0098 | 0.0094 |
| Compensated phase correlation | 183 (63.5%) | 77 | 0.0858 | 0.0487 |
| Adaptive selector | 243 (84.4%) | 38 | 0.0092 | 0.0081 |

![Phase 1 benchmark: joint success and measurement error](results/comparison.png)

Compensation was the main gain. The adaptive selector returned fewer incorrect estimates (7 versus 17 for compensated LK), but rejected more clips and did not improve overall success. All accepted adaptive estimates selected LK.

[Study 1 report](docs/REPORT.md) · [Raw results](results/trials.csv) · [Summary](results/summary.json)

### Study 2 — When does reference compensation help or hurt?

**192 held-out vibrating clips and 32 stationary controls** in harder scenes with translation, rotation, perspective and moving backgrounds. Continuous reliability weighting correctly estimated 45/192 clips versus 41/192 for full manual subtraction. The paired difference was +2.1 percentage points (95% block-bootstrap interval −1.6 to +5.7); this does not establish a reliable overall gain. On the common subset of 133 clips with estimates from both methods, displacement MAE fell from 0.725 to 0.449 px.

![Phase 2 compensation outcomes under different camera conditions](results/phase2/compensation.png)

[Study 2 report](docs/PHASE2_REPORT.md) · [Protocol](docs/PHASE2_PROTOCOL.md) · [Raw results](results/phase2/final.csv)

### Study 3 — Can we avoid false vibration detections?

**195 held-out synthetic clips**: 135 vibrating clips and 60 stationary controls, grouped into 39 scene blocks. The setup tests adaptive affine/projective camera models and a stricter stationary-control gate.

| Method | Correct / 135 vibrating clips | False / 60 stationary controls |
|---|---:|---:|
| Manual reference translation | 61 | 35 |
| Robust affine | 26 | 4 |
| Robust homography | 41 | 12 |
| Adaptive geometry | 44 | 11 |
| Adaptive spectral scan (ungated) | 48 | 32 |
| Adaptive spectral scan (gated) | 8 | 0 |

![Phase 3 benchmark: correct estimates versus false returns](results/phase3/outcomes.png)

The adaptive geometric estimate recovered nine rotation cases that manual translation missed. The stricter gate eliminated all 32 observed false returns from its ungated scan, but retained only eight correct estimates and rejected every 0.08 px test clip. There were 12 stationary scene blocks; the exact 95% interval for the gated false-alarm block rate was 0–26.5%. Zero observed false detections does **not** imply a zero real-world false-alarm rate.

[Study 3 report](docs/PHASE3_REPORT.md) · [Frozen protocol](docs/PHASE3_PROTOCOL.md) · [Raw results](results/phase3/final.csv) · [Reliability curves](results/phase3/reliability.png)

## Physical sensor comparison

The prototype was compared with public laboratory recordings from the [CAMELOT dataset](https://doi.org/10.5281/zenodo.10412857). Both ten-second recordings have nominal Fourier spacing of 0.1 Hz; the fitted estimates are displayed below to show the measured discrepancies, not physical measurement precision beyond the reference.

| Recording | Accelerometer peak | Compensated LK estimate | Absolute difference |
|---|---:|---:|---:|
| Unbraced frame | 3.0125 Hz | 2.9969 Hz | 0.01564 Hz |
| B10 brace | 3.8750 Hz | 3.8776 Hz | 0.00256 Hz |

The Phase 3 gate rejected both recordings. The data provide a limited frequency comparison, not proof that the stricter detector generalizes to physical vibration.

A separate [shaker dataset](https://doi.org/10.5281/zenodo.21400638) exceeded the dashboard's frame limit and timing tolerance. A separate out-of-plane scale diagnostic estimated 0.04950 Hz against 0.05045 Hz in an independent position log. This checks frequency using a different measurement model.

[Full sensor comparison](results/phase3/real-frequency.csv) · [Shaker diagnostic](results/phase3/real-shaker.json) · [Dataset attribution and methods](docs/PHASE3_DATASETS.md)

## Paper and reproducibility

The [research manuscript (PDF)](output/pdf/vibrasense.pdf) includes the research question, literature, methods, experimental design, results, limitations and references. [LaTeX source](paper/vibrasense.tex) and the per-trial data are supplied for review.

The evaluation uses held-out splits and explicitly counts rejected measurements as failures. Synthetic scenes come from a limited generator family; physical displacement accuracy, field false-alarm rates and generalization remain unverified. The manuscript is an **unpublished research manuscript**, not a peer-reviewed paper or accepted publication. See the [publication assessment](docs/PUBLICATION_READINESS.md).

The CPU application and regression tests have passed on macOS (reported by the development run) and Ubuntu ([31-test CI run](https://github.com/Rishikmanche/ai-vibration-analysis/actions/runs/52753645266)). A verified public deployment is not currently available; local reproduction is supported.

---

## Technical guide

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
