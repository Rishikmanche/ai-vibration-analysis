# Phase 2 · Adaptive camera compensation

## Motivation and related work

Phase 1 found that subtracting a fixed reference helped when the camera shook (136/144 successes versus 48/144 without subtraction), but reduced success on fixed-camera recordings (110/144 versus 116/144). Its adaptive selector returned only Lucas–Kanade (LK) on accepted clips. Phase 2 holds the target tracker fixed and asks when a camera reference should contribute to the estimate. It separately compares confidence-gated LK against the unchanged Phase 1 hybrid selector.

Static-reference correction is established. Yoneyama and Ueda used a perspective transform for image-based bridge deflection, and Luo et al. studied illumination and camera vibration in bridge monitoring. A constant translation is simpler but can overcorrect when a reference is farther from the rotation center than the target. The Phase 2 simulator deliberately includes such cases. [Yoneyama and Ueda, 2012](https://doi.org/10.2320/matertrans.I-M2011843) · [Luo et al., 2018](https://doi.org/10.1016/j.engstruct.2018.02.014)

Liu et al. used motion screening and depth constraints for automatic reference selection in digital image correlation. Kong et al. weighted phase-based optical flow by local phase nonlinearity. Here the weights operate on a single reference trajectory, with image-domain diagnostics and agreement across tiles. A group of coherently moving background patches can defeat the agreement test. The study makes no algorithmic priority claim. [Liu et al., 2026](https://doi.org/10.7510/jgjs.issn.1001-3806.2026.01.013) · [Kong et al., 2025](https://doi.org/10.1016/j.ymssp.2024.111933)

Wadhwa et al. amplified phase changes in video using a complex steerable pyramid. Phase 2 introduces no new magnification or phase estimator. The hybrid comparison reuses the Phase 1 Fourier phase-correlation candidate. The risk–coverage analysis follows the selective-prediction framing of Geifman and El-Yaniv. [Wadhwa et al., 2013](https://doi.org/10.1145/2461912.2461966) · [Geifman and El-Yaniv, 2017](https://papers.neurips.cc/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html)

## Evaluation design

The [frozen analysis protocol](PHASE2_PROTOCOL.md) and inference code were committed at `4f341c8`. The calibration artifact was committed at `72ee64a` before the first final run. Phase 1 and the 60 Phase 2 development clips were available to guide the study. A distinct set of 144 clips supplied calibration data. The final set included 192 vibrating clips and 32 stationary-target controls from 56 scene blocks, each observed under still, translation, rotation and perspective camera motion. Frequencies, seeds and video rates differ by split. The same simulation family supplies all three sets, which limits the scope of the holdout.

The generator varies object shape, surface texture, background structure, light, noise, H.264 compression and shutter duty cycle. It simulates blur by sampling the moving scene five times within each exposure and averaging radiance. Ground truth is the commanded image-plane displacement before the camera transform or exposure integration. A separate analytic exposure-averaged amplitude helps distinguish attenuation from other errors. No estimated trajectory receives the ground-truth motion, exposure correction or camera class.

All four compensation policies use the same target LK tracker and spectral estimator. Full subtracts the entire manual reference trajectory. Binary subtracts it only when estimated motion power exceeds four times the estimated error power. Continuous weights the subtraction by the ratio of estimated signal power to signal-plus-error power. Estimate reference noise from two disjoint corner halves, tracking residual from forward–backward errors and spatial consistency from non-overlapping candidate tiles. Report the fixed decision or weight per clip. Automatic policies test the same subtraction using the selected tile.

The Phase 1 confidence comparison runs separately. It uses the original compensated LK estimate and the original hybrid result for the same video and ROIs. For the Phase 2 confidence analysis, a monotonic calibration fit maps each legacy score to an estimated probability. Both calibration fits reached the lower slope bound (0.001), indicating that the old score was poorly aligned with accuracy on these calibration clips. The fit preserves ranking up to ties where scores are clipped before the logit transform. A new logistic fit scores continuous compensation without changing its displacement estimate.

Primary success requires frequency error at most 0.25 Hz and peak amplitude error at most 20%. Failures and abstentions count against success. Error averages use estimates that were returned. For paired differences, scene-block resampling preserves the dependence across the four camera conditions. The final set contains 48 independent moving blocks within the simulator design. The [per-clip CSV](../results/phase2/final.csv) retains failed clips and records method, diagnostics, geometry, error type and operating score.

## Results

**The primary comparison did not establish a gain in joint success.** Continuous weighting succeeded on 45/192 clips (23.4%). Full subtraction succeeded on 41/192 (21.4%). Weighting gained ten clips and lost six. The paired difference was 2.1 percentage points (95% block-bootstrap interval −1.6 to +5.7 points, two-sided sign-randomization p = 0.424).

| Policy | Success / 192 | Rejected / 192 | Frequency MAE (Hz) | Peak MAE (px) | Trace RMSE (px) | Static false / 32 | Median ms / clip |
|---|---:|---:|---:|---:|---:|---:|---:|
| None | 29 | 46 | 4.309 | 0.764 | 0.895 | 23 | 76 |
| Full | 41 | 58 | 3.584 | 0.720 | 0.815 | 21 | 126 |
| Binary | 39 | 53 | 3.843 | 0.678 | 0.805 | 21 | 341 |
| Continuous | 45 | 51 | 3.333 | 0.461 | 0.621 | 22 | 341 |
| Automatic full | 44 | 47 | 3.483 | 0.545 | 0.727 | 24 | — |
| Automatic continuous | 45 | 43 | 3.550 | 0.517 | 0.692 | 23 | 313 |

On the 133 vibrating clips where both continuous and full subtraction returned an estimate, peak MAE was 0.449 px for continuous and 0.725 px for full. Trace RMSE was 0.612 px and 0.819 px, respectively. The difference in trace error persisted on this common subset. The small joint-success gain remains uncertain.

Median runtime uses 24 independently timed clips per reported method on macOS ARM64 with Python 3.14.6, OpenCV 5.1.0 and one OpenCV thread. Continuous took approximately 2.7 times as long as full subtraction. Both adaptive policies track additional tiles. Runtime includes early failures, so the table reports time per clip instead of dividing nominal frames by elapsed time.

| Camera condition | None / 48 | Full / 48 | Binary / 48 | Continuous / 48 | Automatic continuous / 48 |
|---|---:|---:|---:|---:|---:|
| Still | 15 | 13 | 15 | 14 | 13 |
| Translation | 0 | 17 | 11 | 13 | 13 |
| Rotation | 6 | 0 | 5 | 8 | 7 |
| Perspective | 8 | 11 | 8 | 10 | 12 |

For rotation, weighting recovered eight clips that full subtraction missed. The illustrative clip `final-000/rotation` had a 7.4 Hz target. Full subtraction reported 1.849 Hz. With weight 0.578, continuous subtraction reported 7.406 Hz. The reference's detrended Y motion was 2.733 px RMS and the true camera contribution at the target center was 1.280 px RMS. For pure translation, weighting lost four clips against full subtraction and gained none. On `final-001/translation`, full subtraction estimated 7.404 Hz and 0.354 px against 7.4 Hz and 0.35 px. Weighting applied only 0.767 of the track and returned the residual camera peak at 2.154 Hz.

Stationary-target controls show the practical limit. Under rotation and perspective, both manual full and continuous subtraction returned false vibration estimates on all eight controls per condition. None of their eight fixed-camera controls produced false estimates. These results support a narrow claim about geometric mismatch in the simulator rather than a general motion detector.

![Compensation by camera condition and paired intervals](../results/phase2/compensation.png)

### Ablations and automatic references

| Continuous configuration | Success / 192 | Rotation / 48 | Translation / 48 | Conditional trace RMSE (px) |
|---|---:|---:|---:|---:|
| All diagnostics | 45 | 8 | 13 | 0.621 |
| Omit spatial disagreement | 42 | 0 | 17 | 0.810 |
| Omit forward–backward residual | 45 | 8 | 13 | 0.622 |
| Omit split-corner noise | 44 | 8 | 13 | 0.619 |

The spatial term accounted for the rotation recovery and the translation penalty in this block set. Removing the tracking residual left the success decisions identical. Removing split-corner noise lost one success. The per-clip data and the [summary](../results/phase2/summary.json) include paired comparisons for all three ablations. These comparisons are exploratory.

Automatic continuous subtraction tied manual continuous on overall success, with two paired gains and two losses. In 76 clips with moving background patches, an automatic reference was available in 66. It overlapped the decoy on 64/66 selections, and only 11 of those 64 clips succeeded. Their mean subtraction weight was 0.819. On `final-001/still`, the selected tile was 93% decoy. The estimator assigned it weight 0.998 and reported 3.305 Hz, close to the imposed decoy frequency of 3.3 Hz. The target vibrated at 7.4 Hz. Automatic continuous returned false oscillations on three of eight fixed-camera controls, compared with zero for manual continuous. In poor-reference backgrounds, automatic selection found a reference in 61 of 72 attempts. Seven clips failed target tracking before reference selection, and four had no usable candidate. High inter-tile agreement can reflect a coherent moving background.

### Failure analysis at 0.08 px

In the Phase 1 development evidence, compensated LK returned 71 estimates on 96 clips at 0.08 px. All 17 wrong returns were amplitude-only failures, and the other 25 were spectral rejections. The Phase 2 stress set exposed more severe failures. Of 64 final vibrating clips at 0.08 px, continuous compensation returned 40 estimates and succeeded on two. Five clips failed target tracking and 19 failed a spectral check. Of the remaining estimates, 37 missed both tolerances and one missed peak amplitude only. Full compensation succeeded on three, binary on two, and no compensation on one.

| Diagnostic subset | Continuous joint success | Full joint success |
|---|---:|---:|
| CRF 15 | 2/36 | 3/36 |
| CRF 33 | 0/28 | 0/28 |
| Short exposure | 2/44 | 2/44 |
| Long exposure | 0/20 | 1/20 |

Across all amplitudes, continuous succeeded on 40/96 clips at CRF 15 and 5/96 at CRF 33. These are marginal comparisons across finite synthetic blocks, with texture, amplitude and illumination varying as well. The exposure-averaged truth for the 0.08 px cases lay between 0.07075 and 0.07999 px. The maximum predicted attenuation was about 0.0093 px, within the 0.016 px amplitude tolerance. It cannot explain the majority of returned errors, which often followed a residual camera or background frequency. In `final-031/still`, the estimated reference had 0.094 px RMS despite zero commanded camera motion. Full subtraction estimated 0.1145 px, while weighting it by 0.242 returned 0.0930 px. The result illustrates the same-scale noise that can contaminate a true 0.08 px oscillation.

![Failure breakdown at 0.08 pixels](../results/phase2/subpixel.png)

### Confidence at matched coverage

| Accepted per method / 224 | LK risk | Hybrid risk | Accepted clips in common |
|---|---:|---:|---:|
| 56 (25%) | 78.6% | 78.6% | 56 |
| 112 (50%) | 75.0% | 75.9% | 111 |
| 154 (68.75%) | 72.7% | 72.7% | 153 |

Risk is the fraction of incorrect accepted estimates, including false detections on stationary targets. At 50% coverage, LK delivered 28 correct estimates and the hybrid 27. The paired correct-and-returned difference was −0.45 points (95% block interval −1.34 to 0.00 points, p = 1.0). The nine cases where the Phase 1 hybrid chose phase correlation missed the joint accuracy criterion. At its original 0.60 threshold, both methods accepted 151 final clips and returned 110 incorrect estimates each. The original confidence behavior did not transfer to the harder synthetic distribution.

| Scored method | Scored / 224 | Raw Brier | Calibrated Brier | ECE | Accepted at calibration threshold | Incorrect among accepted |
|---|---:|---:|---:|---:|---:|---:|
| LK | 154 | 0.679 | 0.221 | 0.149 | 104 | 78 |
| Hybrid | 158 | 0.667 | 0.219 | 0.156 | 107 | 81 |
| Continuous | 163 | — | 0.190 | 0.127 | 100 | 63 |

The calibration thresholds targeted 50% coverage on calibration data and produced 44.6–47.8% on final data. Even after recalibration the legacy probabilities averaged about 42% while only 27.3% of scored LK and 26.6% of scored hybrid estimates succeeded. The continuous model had the lowest Brier score in its own scored population. The three probabilities were evaluated on different eligible subsets. No score or threshold reliably ruled out false positives on controls. Separate 24-clip timings yielded median 147 ms for both legacy confidence paths.

![Risk–coverage and conditional calibration](../results/phase2/confidence.png)

## Interpretation and limits

The weight responds to disagreement and tracking noise in the reference. It does not distinguish a camera rotation from a moving background with similar spatial support. Even correct tracking of a static reference may estimate the wrong camera displacement for the target location. A translation-only model cannot represent the displacement field of a rotating or tilted camera. Testing a calibrated local transform against the same reference classes is a separate hypothesis for a new holdout.

The simulated camera uses a global shutter and one scene plane. It excludes readout skew, lens distortion, autofocus, electronic stabilization, depth-dependent parallax and real sensor processing. It also uses a single dominant sinusoid and known target boxes. The intervals describe this finite generative experiment and should not be read as empirical field accuracy. The conditional MAE, success rate, false detection count and acceptance coverage address different failure modes and should be read together.

The next study needs repeated recordings from a phone and synchronized displacement reference. The [smartphone protocol](SMARTPHONE_PROTOCOL.md) specifies instrumentation, split boundaries, exposure and timing measurements, calibration, uncertainty and trial accounting. No physical test was carried out here.

## Reproduction and software verification

See the [README](../README.md) for commands. The repository contains [development](../results/phase2/dev.csv), [calibration](../results/phase2/calibration.csv) and [final](../results/phase2/final.csv) trial files, the [frozen scoring fit](../results/phase2/calibration.json), [runtime measurements](../results/phase2/runtime.csv) and the [summary and calibration curves](../results/phase2/summary.json). The Phase 1 dashboard, source, samples and benchmark artifacts are preserved. The Phase 2 entry point and figures use the same CPU dependencies.

To inspect one reported case without regenerating the split:

```python
from backend.compensation import analyze_compensation
from experiments.phase2.synthetic import cases, render

example = next(c for c in cases("final")
               if (c.block, c.camera) == ("final-000", "rotation"))
render(example, "rotation-example.mp4")
result = analyze_compensation("rotation-example.mp4", example.target, example.reference)
print({name: value["frequency_hz"] for name, value in result["measurements"].items()})
```

One reporting correction computes the union of overlapping decoy rectangles when labeling selected patches. It uses saved region coordinates and does not change video frames, reference selections, model scores or error metrics.
