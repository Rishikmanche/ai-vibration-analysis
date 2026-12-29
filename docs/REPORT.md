# Reliability-aware vibration estimation from a single camera

**Rishik Manche · VibraSense AI**

Computer vision research prototype · Synthetic evaluation

## Research question

When a camera moves with respect to a vibrating target, how much error comes from camera motion, and can measured tracking quality help choose between sparse optical flow and phase correlation? We test a clip-level selector on a controlled synthetic rig. The primary endpoint combines frequency and peak amplitude accuracy. Rejected clips count against the endpoint, so a method cannot improve its success rate by reporting only easy clips.

## Literature and design choices

Lucas and Kanade introduced gradient-based image registration [1]. The prototype uses pyramidal Lucas–Kanade (LK) to estimate translations from corners. A review of vision-based structural displacement measurement emphasizes projection geometry, tracking and calibration [2]. This motivates reporting image-plane units unless the user supplies a physical scale. Feng et al. compared camera measurements with laser displacement data using upsampled cross-correlation [3]. Luo et al. studied low contrast and camera vibration in bridge monitoring [4]. These studies motivate testing camera compensation and a correlation baseline under controlled degradation.

Wadhwa et al. [5] amplify temporal changes in the phase of a complex steerable pyramid. Here a windowed Fourier phase correlation estimates one translation per region. The orange overlay displays that measured trajectory at an enlarged scale. It does not alter the images used for estimation. Recent work by Kong et al. uses phase nonlinearity to weight motion components [6] and spatially aggregate coherent measurements [7]. This project tests a simpler alternative using whole-clip tracker diagnostics and fit residuals. It makes no priority claim.

## Measurement pipeline

1. **Time base.** Decode the first video stream with PyAV. Each frame time is its presentation timestamp multiplied by its time base, relative to the first timestamp. The sampling rate is $f_s=(N-1)/(t_{N-1}-t_0)$. Reject missing timestamps, damaged frames, short sequences and intervals deviating more than 5% from the mean. Interpolate the signed trace to a uniform grid spanning the same interval.
2. **Lucas–Kanade.** Detect up to 48 Shi–Tomasi corners in the first frame. Track from that frame directly to each later frame with a 21 × 21 window and two additional pyramid levels. Reject failed tracks and forward–backward errors ≥0.75 px. Filter translation outliers using a radius of 2.5 times the median distance from the median shift, with a 0.5 px floor. Require at least six inliers and at least one third of initial points. Use the median inlier shift. Direct registration avoids accumulating frame-to-frame errors.
3. **Phase correlation.** Subtract the crop mean, apply a Hann window and use OpenCV phase correlation between the first crop and each later crop [8]. OpenCV locates a correlation peak and estimates a subpixel shift from its weighted centroid. Reject a response below 0.1 or a shift larger than one quarter of the smaller crop dimension. Both trackers operate at native resolution.
4. **Camera motion.** Track the reference separately with LK. Subtract its translation from the target translation before taking the chosen component. For vertical motion, $d_i=(y_i-y_0)-(r_i-r_0)$. The raw LK control omits the second term. The reference is a separate fixed region in every experiment. The optional dashboard fallback uses all features outside a 24 px margin around the target. The benchmark does not evaluate that fallback.
5. **Spectral estimate.** Remove a fitted line from the signed displacement. Apply a Hann window and a real FFT [9]. Scale one-sided amplitudes by twice the reciprocal of the window sum, with the Nyquist bin counted once. Discard DC. Reject a peak at the first positive bin or the last bin, a peak below 0.02 px, or a peak less than five times the median positive-bin magnitude. Interpolate the log magnitudes of the peak and its two neighbors with a parabola. At this frequency, fit sine, cosine, constant and linear terms by least squares. The norm of the sine and cosine coefficients is **peak amplitude**. The residual RMS describes the single-tone fit. The FFT bin width is $f_s/N$. Interpolation refines the estimate within a bin without increasing the ability to resolve nearby tones.

The downloadable data distinguish the signed trajectory from frame zero, the detrended trace, the fitted peak amplitude and the spectral amplitudes. For a scale $s$ in mm/px the physical peak is $sA$. Scale accuracy depends on the user's geometry and calibration. The synthetic ground truth is specified in pixels.

## Adaptive selection

The two candidate models estimate the probability of **joint success**. A vibrating clip succeeds if the absolute frequency error is at most 0.25 Hz and the absolute peak error is at most 20% of the true peak. A stationary control has no defined vibration frequency. Any reported oscillation on a stationary control is a false detection.

Each model uses four observables from a candidate that completed tracking and passed the spectral checks:

- log fitted peak in pixels
- log of (fit residual RMS + 0.001 px) divided by peak amplitude
- median fraction of LK inliers, or median phase-correlation response
- median fraction of reference LK inliers

Standardize each feature on valid calibration examples for that method. Fit logistic regression by minimizing summed binary cross-entropy plus half the squared coefficient norm, excluding the intercept. The stored coefficients, means, scales and training counts are in [calibration.json](../backend/calibration.json). Calibration used 135 LK and 116 phase estimates, of which 127 and 104 met both tolerances. The models use no test labels or ground truth at inference.

Choose the valid candidate with the higher score. If only one is valid, use its score. Withhold the result if both fail or the winning score is below 0.60. The threshold is a fixed design choice. The selector operates on the entire trace to avoid introducing artificial discontinuities through frame-level switching.

## Experimental design

The [generator](../experiments/synthetic.py) creates a textured test plate over a fixed, perforated fixture. The target translates vertically by $A\sin(2\pi ft+\phi)$. Separate seeded texture and phase draws generate the scene. The whole image moves under the camera perturbation. A 4× spatial grid, Gaussian prefilter and bilinear sampling allow noninteger shifts. Ground truth is the commanded displacement before sampling and compression. The resulting clips are encoded with H.264, YUV 4:2:0, CRF 20, single-threaded libx264, then decoded by the same pipeline as uploads.

| Factor | Calibration | Held-out test |
|---|---|---|
| Frequency (Hz) | 2.3, 7.1, 10.2 | 1.35, 4.7, 11.4 |
| Peak amplitude (px) | 0.10, 0.60, 1.60 | 0.08, 0.40, 2.00 |
| Frame rate | 30 fps | 32 fps |
| Seeds | 17 | 101, 203 |
| Lighting | 1.0 or 0.36 gain | Same |
| Noise | Gaussian σ 0 or 16 intensity levels | Same |
| Motion blur proxy | Vertical box kernel of 1 or 7 px | Same |
| Camera motion | Still or sinusoidal shake | Same |

Each split crosses all factors for three-second, 320 × 180 clips. Shake adds 1.5 px peak horizontal motion at 1.1 Hz and 2.0 px vertical motion at 2.2 Hz with a 0.53 rad phase offset. Blur is a fixed directional filter applied before noise, an approximation to motion blur rather than a velocity-dependent exposure simulation. Noise is independent across pixels and frames and shared across color channels. Values are clipped before encoding.

The calibration split has 144 moving clips and eight stationary-target controls. The held-out split has 288 moving clips and eight controls. Controls cross lighting, noise and camera conditions with no added blur. The two bundled demonstration clips are outside both evaluations. The holdout tests new textures, frequencies, amplitudes and sampling rate on the same type of fixture.

The [evaluation script](../experiments/evaluate.py) times separate serial passes in seeded random order for raw LK, compensated LK, compensated phase and the full adaptive estimator. Time includes opening and decoding the file, registration, spectral analysis and selection. It excludes video generation, HTTP, plotting and rendering. The two ablations reuse adaptive outputs. **No gate** returns the higher-scoring valid candidate regardless of score. **Equal mix** averages the two signed trajectories before spectral estimation, falling back to a sole valid candidate. The ablations have no separate timing.

Absolute errors and trace RMSE use available estimates only. RMSE compares the estimated detrended trace to the known trajectory after removing its own fitted line. Report both conditional errors and success over all moving clips. Calibration uses every scored selection before gating, including stationary controls. Brier score is the mean squared difference between score and binary success. Expected calibration error (ECE) is the count-weighted mean absolute difference between mean score and observed success in five equal-width bins. A method with no valid candidate contributes to failures but cannot contribute a score.

## Held-out results

**Camera compensation produced the main gain.** On the 144 moving clips with camera shake, raw LK met both tolerances on 48 clips. Relative LK succeeded on 136. Its frequency MAE fell from 2.794 Hz to 0.011 Hz, with six rejections. On the 144 fixed-camera clips, raw LK succeeded on 116 and relative LK on 110. Subtracting a noisy reference can add error when the camera is stationary.

The table covers all 288 vibrating test clips. The error columns are conditional on a returned estimate. Success counts include rejections in the denominator. Static false detections use a separate set of eight controls. CPU measurements are medians across moving clips on macOS 26.7.3 ARM64, Python 3.14.6, OpenCV 5.1.0, NumPy 2.6.0, SciPy 1.18.1 and PyAV 19.1.0. OpenCV and the video decoder each used one thread.

| Method | Joint success | Rejected | Frequency MAE (Hz) | Peak MAE (px) | Trace RMSE (px) | CPU fps | Static false detections |
|---|---:|---:|---:|---:|---:|---:|---:|
| Raw LK | 164 (56.9%) | 15 | 1.47642 | 0.64222 | 0.75635 | 394 | 4/8 |
| Relative LK | 246 (85.4%) | 25 | 0.00976 | 0.00936 | 0.04872 | 299 | 0/8 |
| Relative phase | 183 (63.5%) | 77 | 0.08581 | 0.04869 | 0.12695 | 371 | 1/8 |
| Adaptive | 243 (84.4%) | 38 | 0.00923 | 0.00809 | 0.04918 | 283 | 0/8 |
| No gate | 246 (85.4%) | 22 | 0.04949 | 0.00990 | 0.04873 | — | 1/8 |
| Equal mix | 247 (85.8%) | 22 | 0.05149 | 0.02311 | 0.07153 | — | 1/8 |

![Comparison of joint success and conditional errors](../results/comparison.png)

**The adaptive selector did not outperform relative LK on overall success.** All 250 accepted clips used LK. The selector gained zero successes over LK and lost three. It reduced the number of incorrect returned estimates from 17 to seven by rejecting more clips. Accuracy among returned estimates rose from 93.5% to 97.2%. The small reduction in conditional MAE reflects a change in coverage. The adaptive trace RMSE was slightly higher, and the extra tracking work reduced median throughput.

**Ablations.** Both candidates failed on 22 vibrating clips. The confidence gate rejected another 16, including three correct estimates and 13 incorrect ones. Without the gate, phase correlation was selected three times on vibrating clips. All three missed the amplitude tolerance, and one missed the frequency by 10.55 Hz. The gate withheld all three. Equal mixing gave the most joint successes, four more than adaptive, with larger conditional errors. These outcomes favor compensated LK as a simple default for this fixture.

### Robustness

All 192 clips at 0.40 and 2.00 px passed with both relative LK and adaptive selection. The 0.08 px group accounted for every adaptive failure. Its 20% amplitude tolerance is only 0.016 px. Within that group, adaptive succeeded on 51 of 96 clips, relative LK on 54 and relative phase on 12. All 250 accepted adaptive estimates were within the frequency tolerance, so the seven missed cases failed on amplitude.

| Held-out condition | Relative LK successes | Phase successes | Adaptive successes |
|---|---:|---:|---:|
| Normal light | 131/144 | 98/144 | 130/144 |
| Dim | 115/144 | 85/144 | 113/144 |
| No added noise | 119/144 | 88/144 | 116/144 |
| Noise σ 16 | 127/144 | 95/144 | 127/144 |
| No added blur | 128/144 | 101/144 | 126/144 |
| 7 px blur | 118/144 | 82/144 | 117/144 |
| Fixed camera | 110/144 | 85/144 | 110/144 |
| Camera shake | 136/144 | 98/144 | 133/144 |

The noise condition had more successes for every method. This is a descriptive result for these encoded clips. The experiment does not isolate why, and the two textures provide little evidence for generalization.

### Reliability

The 267 scored selections had a Brier score of 0.0413 and five-bin ECE of 0.0465. The other 29 clips had no valid candidate. The highest bin contained 219 selections, with a mean score of 98.4% and observed success of 97.7%. The 0.6–0.8 bin underestimated success by 24.6 percentage points. The small number of low-scoring clips limits the calibration evidence.

| Score interval | Count | Mean score | Observed success |
|---|---:|---:|---:|
| 0.0–0.2 | 3 | 7.4% | 0.0% |
| 0.2–0.4 | 6 | 26.2% | 0.0% |
| 0.4–0.6 | 8 | 55.4% | 37.5% |
| 0.6–0.8 | 31 | 68.9% | 93.5% |
| 0.8–1.0 | 219 | 98.4% | 97.7% |

![Performance across amplitude and blur, with empirical reliability](../results/robustness.png)

The [trial CSV](../results/trials.csv) contains 1,776 rows, one per test clip and method. The [summary](../results/summary.json) includes the full breakdown by factor. The two sample videos illustrate the system separately from the benchmark.

## Limits and next experiment

This is a controlled test of small, translational, nearly sinusoidal image motion. Both compensated methods share the same reference tracker, so its errors can affect both. Synthetic texture is unusually favorable to corner detection. The held-out seeds do not test new camera geometry, resolution, materials, structural modes or acquisition hardware. A high model score cannot establish physical accuracy outside this distribution.

A useful next experiment would record a textured plate on a shaker with a synchronized reference instrument, an in-plane ruler and a separate fixed reference target. Vary exposure time, surface texture, camera distance and mount stiffness. Compare the full signed trace and phase with the instrument after aligning timestamps. A public candidate, [XJTU-DV Beam](https://zenodo.org/records/17447083), pairs laser vibrometer data with [event-camera observations](https://gr.xjtu.edu.cn/lixiang/zh_CN/zhym/1074000/list/index.htm). It would require a separate event-to-frame protocol. No real-world ground truth was used here.

## Repository audit

The starting revision was `f530551`. At startup, the original FastAPI lifespan constructed YOLO on MPS, with a CPU fallback. The vision module imported Torch and globally changed its loading behavior. The root dependency list used open-ended constraints while the backend had a second pinned list. The server opened a local webcam by default, shared camera state across connections and accessed Supabase. The earlier deployment fix in `b587196` changed paths and packaging. No Railway build logs were available to establish the cause of prior failures.

The original calculation took the RMS of unsigned frame-to-frame shifts, scaled it by a fixed 0.05 mm/px and estimated frequency from mean brightness using an assumed 30 fps. A detection miss could generate simulated measurements and health scores. The revised application uses explicit sample selection, signed trajectories and failure messages. It removes health scores, fabricated history, emergency contacts, remote storage and the server-side camera workflow. It preserves the FastAPI entry point, dashboard navigation, camera overlay, region controls and plots.

The branch removes `backend/.env` from tracking and ignores local environment files. The original commits remain intact, so any secrets stored there should be rotated. No credentials are required for this prototype.

## References

1. B. D. Lucas and T. Kanade (1981). [An iterative image registration technique with an application to stereo vision](https://publications.ri.cmu.edu/an-iterative-image-registration-technique-with-an-application-to-stereo-vision-ijcai). IJCAI.
2. Y. Xu and J. M. W. Brownjohn (2018). [Review of machine-vision based methodologies for displacement measurement in civil structures](https://doi.org/10.1007/s13349-017-0261-4). Journal of Civil Structural Health Monitoring.
3. D. Feng, M. Q. Feng, E. Ozer and Y. Fukuda (2015). [A vision-based sensor for noncontact structural displacement measurement](https://doi.org/10.3390/s150716557). Sensors 15, 16557–16575.
4. L. Luo, M. Q. Feng and Z. Y. Wu (2018). [Robust vision sensor for multi-point displacement monitoring of bridges in the field](https://doi.org/10.1016/j.engstruct.2018.02.014). Engineering Structures 163, 255–266.
5. N. Wadhwa, M. Rubinstein, F. Durand and W. T. Freeman (2013). [Phase-based video motion processing](https://doi.org/10.1145/2461912.2461966). ACM Transactions on Graphics 32(4), article 80, SIGGRAPH 2013.
6. Y. Kong, S. Lee, Y. Miao, H. Nam, J. Y. Jeon and G. Park (2025). [Phase nonlinearity–weighted optical flow for enhanced full-field displacement measurement and vibration imaging](https://doi.org/10.1016/j.ymssp.2024.111933). Mechanical Systems and Signal Processing, article 111933.
7. Y. Kong, S. Lee, S. H. Jeong and G. Park. [Virtual sensor grids for full-field vibration measurement via superpixel segmentation and phase-based optical flow](https://doi.org/10.1016/j.ymssp.2025.113414). Mechanical Systems and Signal Processing, article 113414.
8. [OpenCV phaseCorrelate documentation](https://docs.opencv.org/4.x/d7/df3/group__imgproc__motion.html). Implementation reference.
9. F. J. Harris (1978). [On the use of windows for harmonic analysis with the discrete Fourier transform](https://ieeexplore.ieee.org/document/1455106/). Proceedings of the IEEE 66(1), 51–83.
