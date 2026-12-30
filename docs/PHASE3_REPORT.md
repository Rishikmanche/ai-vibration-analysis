# Camera motion, reliability and false detections

**Rishik Manche · Independent research**

An image of a stationary target can oscillate when the camera moves. Phase 2 found that a weighted reference still produced 22 false returns on 32 synthetic stationary controls. Phase 3 asks whether a spatial camera model or a stricter detector reduces the error. The [protocol](PHASE3_PROTOCOL.md) and [calibration](../results/phase3/calibration.json) were committed at `d871b65` and `9dc8f8d` before the first final run. The two earlier benchmarks supplied development evidence.

## Results on 195 held-out synthetic clips

There were 135 moving clips in 27 blocks and 60 static controls in 12 blocks. Every scene was tested under five different camera paths. A return counts as correct only when its frequency is within 0.25 Hz and its fitted peak is within 20% of the commanded value. Errors in the table use returned estimates on vibrating clips. A rejected clip counts against joint success. Timings use ten separately decoded three-second clips on Apple silicon with a single OpenCV thread.

| Estimator | Correct / 135 | Returned / 135 | False / 60 | Frequency MAE (Hz) | Peak MAE (px) | Trace RMSE (px) | CPU ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| No compensation | 36 | 126 | 48 | 3.368 | 0.655 | 0.791 | 57 |
| Manual translation | 61 | 122 | 35 | 2.418 | 0.541 | 0.590 | 79 |
| Reliability-weighted | 57 | 124 | 35 | 2.468 | 0.323 | 0.450 | 258 |
| Robust affine | 26 | 57 | 4 | 1.842 | 0.254 | 0.416 | 268 |
| Robust homography | 41 | 96 | 12 | 2.365 | 0.293 | 0.472 | 296 |
| Local translation | 46 | 125 | 33 | 2.972 | 0.440 | 0.645 | 237 |
| Adaptive geometry | 44 | 91 | 11 | 2.074 | 0.289 | 0.440 | 361 |
| Adaptive without anchor | 40 | 93 | 11 | 2.327 | 0.318 | 0.478 | 338 |
| Adaptive spectral scan | 48 | 102 | 32 | 1.985 | 0.263 | 0.404 | — |
| Adaptive scan with null gate | 8 | 8 | 0 | 0.0008 | 0.026 | 0.047 | 364 |
| Phase 1 gated LK | 57 | 118 | 35 | 2.669 | 0.558 | 0.612 | 117 |
| Phase 1 hybrid | 56 | 119 | 35 | 2.661 | 0.579 | 0.629 | 120 |

![Correct and false returns for each estimator](../results/phase3/outcomes.png)

### Paired comparisons

The primary comparisons use paired counts on the same camera paths. The intervals resample entire scene blocks. The sign test enumerates the null distribution of the signed block differences. The exploratory comparisons use unadjusted p-values.

| Comparison | Wins | Losses | Difference (points) | 95% interval (points) | Exact p |
|---|---:|---:|---:|---:|---:|
| Adaptive vs. translation | 14 | 31 | −12.6 | −27.4 to +1.5 | 0.127 |
| Adaptive vs. affine | 19 | 1 | +13.3 | +6.7 to +20.7 | 0.002 |
| Adaptive vs. homography | 3 | 0 | +2.2 | 0.0 to +5.9 | 0.500 |
| Gated adaptive vs. ungated scan | 0 | 40 | −29.6 | −43.0 to −17.8 | 0.00024 |
| Gated adaptive vs. gated homography | 4 | 0 | +3.0 | 0.0 to +7.4 | 0.500 |

The adaptive geometry pass took about 4.6 times as long as the single manually selected reference. Accuracy gains over fixed homography were small. Under rotation, the adaptive method recovered nine clips and manual translation recovered zero. Under pure translation, manual subtraction recovered 19 and adaptive geometry recovered 11. The fixed affine model returned no estimates under perspective or parallax. The corresponding fixed projective model recovered nine and five respectively.

![Geometry outcomes by camera and amplitude](../results/phase3/geometry.png)

### False alarms and coverage

The block-rank gate removed all 32 false returns from the same ungated spectral scan. False returns fell from eight of 12 stationary blocks to zero. The exact 95% interval for the gated block rate remains 0–26.5%. The paired false-return difference was −53.3 points (95% interval −78.3 to −26.7, p = 0.0078). The cost was 40 lost correct estimates. Only 8/135 vibrating clips passed the gate, from three scenes at 1.4 px. A small conditional error on this subset is a poor summary of the detector's utility.

The calibration statistic takes the maximum over all five camera paths per stationary block. The acceptance rule uses the upper-tail rank with ties counted against detection. The nominal 0.10 level corresponds to at most 2/25 under exchangeability of independent stationary blocks at a fixed detector. The small number of blocks and the possibility of real-world distribution shift limit that interpretation. The ungated scan supplied 134 scored clips. Its fitted joint-success probability had a Brier score of 0.261 and five-bin calibration error of 0.219. At 40% coverage, the adaptive ranking had 51.3% incorrect returns, compared with 53.8% for legacy LK. The rank gate and fitted probability serve different purposes.

![Risk–coverage curves and empirical calibration](../results/phase3/reliability.png)

### Ablations and failure cases

- The adaptive selector chose global translation on 42 of 195 clips, affine on 40 and homography on 52. The remaining 61 had no viable model. Of the 134 usable traces, 43 failed the legacy FFT checks. The detector's ungated scan retained all 134, of which 126 failed the stationary-null gate.
- Removing the independent anchor lost four successes, all in majority-decoy scenes. The original adaptive FFT returned a peak within 0.12 Hz of the 3.35 Hz decoy on 35 clips containing a decoy, including 24 with majority coverage. The ungated spectral scan returned 33 such peaks, including 22 with majority coverage. Proximity alone cannot identify the cause of every peak.
- In the 30 vibrating clips with a poor-texture background, the adaptive model rejected all 30. The manual reference recovered 15. In parallax control `final-028/parallax`, a target with zero motion produced a 1.933 Hz scan peak near the moving layer's 1.93 Hz. One global warp cannot align two independently moving image planes.
- Removing split-half coherence gave the same set of correct and false returns after calibration. Removing the reprojection term dropped the gated success count from eight to five. A detector with manual translation and the same null procedure returned no estimates on vibrating clips and one false return on controls.
- For 0.08 px, adaptive geometry returned 24 of 45 estimates. Six met both tolerances, five missed amplitude only, one missed frequency only and 12 missed both. The gated detector rejected all 45. The 20% tolerance at this amplitude is 0.016 px.
- The old hybrid chose phase correlation nine times. Each missed the joint criterion. Its 56 successes compare with 57 for gated LK alone. The median 3 ms difference across ten timings is too small a sample for a general runtime conclusion.

## Independent physical recordings

The [CAMELOT data](https://doi.org/10.5281/zenodo.10412857) provide two matched impact tests on a laboratory frame. Both camera windows ran from 4.84 to 14.80 s at 25 fps. The same upper-left joint and stationary window supplied the [target and reference](../experiments/phase3/regions.json). The 200 Hz acquisition provided six directional acceleration channels. I pooled their power spectra over the ten seconds following the hammer peak at 5.05 s for the unbraced case and 5.03 s for the B10 brace. These are separate clocks. The comparison uses the strongest in-band line in each decay.

| Source or method | Unbraced (Hz) | B10 brace (Hz) |
|---|---:|---:|
| Independent accelerometer array | 3.0125 | 3.8750 |
| Raw Lucas–Kanade | 2.9961 | 3.8761 |
| Reference-subtracted Lucas–Kanade | 2.9969 | 3.8776 |
| Reference-subtracted phase correlation | 3.0009 | Rejected |
| Phase 3 manual translation | 2.9952 | 3.8777 |
| Phase 3 reliability weighting | 2.9947 | 3.8769 |
| Adaptive geometry with original FFT | 2.9879 | Rejected |
| Adaptive scan before gating | 2.9969 | 3.8739 |
| Adaptive scan after gating | Rejected | Rejected |

The dashboard hybrid selected compensated LK twice. The absolute differences from the sensor peaks were 0.01564 and 0.00256 Hz. The 10 s records have 0.1 Hz Fourier spacing. The extra digits identify the fitted peaks. Raw tracking also agreed closely. These recordings offer little evidence for a benefit from compensation.

Both geometric selections used global translation. Affine lacked stable consensus in both clips. Homography failed the spectral check in the first and the fit in the second. The original adaptive FFT rejected the braced case because its strongest peak fell outside the usable band. The band-limited scan produced two candidates with fitted peaks of 0.099 and 0.070 px. Both had a synthetic null rank of 0.92, above the acceptance threshold of 0.10. This is direct evidence of lost coverage on the two damped responses. The [full comparison](../results/phase3/real-frequency.csv) and [per-video diagnostics](../results/phase3/real-camelot.json) retain all methods and rejection reasons.

The [Zhang et al. shaker](https://doi.org/10.5281/zenodo.21400638) is a separate compatibility check. The dashboard estimator rejected the 2,596-frame input at its 1,800-frame limit. The frame intervals also ranged from 47.2 to 64.8 ms, beyond the allowed variation. A separate scale diagnostic tracked checkerboard corners using all 2,596 timestamps. The relative image scale peaked at 0.04950 Hz, compared with 0.05045 Hz in the independent 1 kHz position log. The 130 s recording and 79.28 s log have different durations. The [diagnostic](../results/phase3/real-shaker.json) compares frequency only. It supplies no evidence of in-plane displacement accuracy.

## Reproducibility and limits

The [data provenance](PHASE3_DATASETS.md) gives the public recordings and sensor mappings. The [manuscript](../output/pdf/vibrasense.pdf) describes the equations, background literature and physical comparison. The synthetic measurements are a controlled stress study. The chosen amplitudes, exposure model and single planar fixture family constrain the inference. The frozen results are available as [individual trials](../results/phase3/final.csv), [per-method statistics](../results/phase3/summary.json) and [timings](../results/phase3/runtime.csv). The [README](../README.md) has the exact commands.
