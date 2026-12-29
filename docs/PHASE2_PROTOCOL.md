# Phase 2 synthetic analysis protocol

## Question and design

Does reducing camera subtraction when the reference is weak or inconsistent improve success over full subtraction? The Phase 1 benchmark motivates this question and is treated as development evidence. The original implementation, benchmark and dashboard are the baseline. This protocol and the inference code are committed before running the final split. This is an internal analysis plan, not an externally registered study.

The primary comparison is **manual continuous weighting versus manual full subtraction** on all final vibrating clips. Rejecting any clip counts as a failure. A correct estimate requires dominant-frequency error ≤0.25 Hz and peak-displacement error ≤20%, both against instantaneous commanded motion. No amplitude-dependent changes to the tolerance are permitted. Camera conditions, the binary gate, automatic references, ablations, and confidence comparisons are secondary descriptive analyses. Stationary targets are tested separately and every returned periodic estimate is a false detection.

## Splits

| Split | Seed | Moving blocks | Stationary blocks | Clips | Rate | Frequencies (Hz) |
|---|---:|---:|---:|---:|---:|---|
| Phase 2 development | 11021 | 12 | 3 | 60 | 30 fps | 2.2, 6.3, 9.9 |
| Phase 2 calibration | 22031 | 30 | 6 | 144 | 36 fps | 1.7, 5.4, 11.1 |
| Phase 2 final | 33037 | 48 | 8 | 224 | 40 fps | 2.6, 7.4, 12.7 |

Each block reuses one fixture, texture, vibration phase, exposure and nuisance setting across four paired camera trajectories. Seeds and frequencies are disjoint across the three splits. Factor levels within each split are independently permuted with balanced marginals. This is a blocked design with shared generators and fixed factor levels across splits, so it tests held-out realizations and frequencies within one simulator family.

Vary target peak (0.08, 0.35 and 1.4 px), target appearance (speckle, stripes or weak texture), plate/disk/strip geometry, clean/poor/moving-decoy background, illumination gain (1 or 0.45), additive noise (0 or 9 levels), H.264 CRF (15 or 33), and shutter duty cycle (0.12 or 0.85). The 3 s, 256 × 160 clips use continuous target motion and camera transforms. Every pixel averages five equally spaced midpoint samples of radiance in its frame exposure. This models global-shutter motion blur that changes with motion direction and speed. Camera projection is projective on one plane. There is no rolling-shutter simulation, lens distortion, or depth parallax. Compare the original instantaneous peak with the analytic box-exposure attenuated peak as a secondary error diagnostic. Inference receives neither of them.

## Fixed inference and diagnostics

Use the original pyramid LK target tracker, original FFT estimator, and decoded presentation timestamps. Estimate the projected camera displacement in a chosen axis from a manually fixed reference patch or from one automatically selected tile. A reference tile has up to 16 corners and requires at least six retained tracks and at least two per corner half in every frame. Use forward–backward error below 0.75 px. The reference estimate is the coordinate-wise median displacement from frame zero. Exclude tiles intersecting the target plus 12 px. Pick the available tile minimizing the 2D detrended RMS difference from the median candidate trajectory plus its estimated noise and forward–backward residual and a small inlier-fraction penalty.

For a reference with detrended axis motion power $P$, subtract squared noise $N$ estimated as half the RMS of the detrended difference between two disjoint corner-half medians, squared. Define $S=\max(P-N,0)$. Let $R$ be squared median forward–backward error, $D$ the squared RMS deviation from the median trace of non-overlapping neighbor tiles, and $F=0.015^2$ px². If there are no independent neighbors, use 0.10 px of spatial uncertainty. Set $E=N+R+D+F$.

- None uses $w=0$. Full uses $w=1$ and requires a valid reference.
- Binary uses $w=1$ if $S\ge4E$ and $w=0$ otherwise.
- Continuous uses $w=S/(S+E)$. Binary and continuous fall back to $w=0$ on reference failure.
- The three ablations remove $D$, $R$, or $N$ individually. Removing $N$ also omits its subtraction from $P$.
- Automatic full and continuous repeat the same formulas with the selected tile. A selected tile is classified as a decoy when at least half of its first-frame rectangle overlaps labeled moving background patches. Neither the labels nor camera motion truth enter selection.

The weight is fixed across the clip, so changing the weight cannot introduce framewise steps into the FFT signal. Subtract $w$ times the reference trace from the target before detrending and spectral estimation. Translation is deliberately the only compensation geometry. Rotation and perspective are stress tests for that assumption. This weight is inspired by a signal-to-error power ratio. The errors need not be independent, and the diagnostic terms are surrogates.

## Confidence and statistics

The matched confidence comparison uses the Phase 1 compensated LK score and the existing Phase 1 hybrid selector on the **same** Phase 1 target/reference settings. Use the stored Phase 1 classifier unchanged to rank candidates. Fit a monotonic logit recalibration of each selected score on the calibration split. For continuous compensation, fit a separate L2-regularized logistic score from log peak, log residual-to-peak ratio, target/reference inliers and compensation strength.

For each scored method, fix its threshold from calibration scores to target 50% coverage of all calibration clips, including controls and clips with missing estimates. Report actual final coverage without adjusting this threshold. Also compare final risks at exactly equal top-ranked counts corresponding to 25%, 50%, and the largest coverable count shared by both legacy methods. If either method cannot cover the stated fraction, use the largest shared count. Ranking uses scores and clip IDs only. Score ties resolve by clip ID. Risk counts incorrect accepted estimates including false detections on static controls. Publish the full curves, raw and recalibrated Brier scores, five-bin reliability and ECE conditional on a score.

Calculate paired changes in success over the same clip IDs. Bootstrap 5,000 scene blocks, retaining their four camera conditions, for percentile intervals. Use an exact two-sided block sign-randomization test of the paired success count under blockwise exchangeability. Treat its p-value and interval as descriptive for the simulator design. Secondary comparisons do not establish significance. For matched coverage, intervals condition on the chosen rankings and top counts. Summarize absolute errors and detrended trace RMSE conditional on a returned estimate separately from success across all clips.

Report rejections and wrong estimates by factor, with a dedicated 0.08 px failure breakdown. Report clip runtime for the first six moving final blocks across all four camera trajectories. Randomize per-clip execution order for isolated CPU passes and include decode, tracking and spectral work. Include early failures in clip time and report milliseconds, since those passes can terminate before decoding every frame.

## Release check

The final script reads the frozen calibration artifact and writes to a separate results directory. Do not use its results to change thresholds, choose a winner for specific conditions, remove failed clips, or repeat the holdout after altering inference. Any future algorithm revision requires a new test split. Ordinary fixes to plotting, diagnostics reporting, or documentation can reuse the frozen final outputs.
