# Reliability-weighted reference subtraction for video vibration estimation

**Rishik Manche · VibraSense AI**

Manuscript draft · Synthetic study

## Abstract

Reference subtraction can suppress apparent target motion caused by a moving camera, but a noisy or spatially mismatched reference can add error. We compared zero, full, binary and reliability-weighted compensation using a common Lucas–Kanade tracker. A separate test compared gated Lucas–Kanade with a previously implemented optical-flow and phase-correlation selector at matched coverage. We evaluated 192 vibrating clips and 32 stationary controls, comprising 56 held-out synthetic scene blocks under four camera trajectories. The simulation varied surface texture, geometry, compression and exposure-integrated blur. Weighted subtraction succeeded on 45 vibrating clips and full subtraction on 41. The paired difference was +2.1 percentage points (95% block-bootstrap interval −1.6 to +5.7). Weighting improved success from zero to eight under rotation and reduced it from 17 to 13 under translation. At 50% coverage, gated Lucas–Kanade and hybrid selection returned 28 and 27 correct estimates, respectively. An automatic reference selector frequently tracked moving background patches, and both manual compensation methods produced false detections under projective motion. Partial compensation reduced displacement errors on this simulator, with limited evidence for a higher probability of success. Independent physical measurements are needed to assess transfer.

## 1. Introduction

Video-based vibration estimation relies on the difference between observed target motion and image motion introduced by the camera. A stationary image feature can serve as a reference, but tracking errors or differences in projection can make its apparent displacement disagree with the camera contribution at the target. An earlier VibraSense benchmark on a textured synthetic fixture found that full reference subtraction substantially improved frequency-and-amplitude success under camera shake and reduced it slightly when the camera was fixed. Its confidence-gated hybrid also accepted only Lucas–Kanade traces. These observations motivate two questions: when does partial reference subtraction beat full subtraction, and does phase correlation improve a confidence-gated estimator at the same coverage?

Camera movement correction using perspective transformation and fixed features has been demonstrated in digital image correlation and bridge monitoring [1,2]. Related studies use automatic feature selection with depth cues or weight phase-based motion by local reliability [3,4]. Phase-based video magnification [5] is relevant to interpreting subtle motion, but our estimator uses the existing reference tracks and measures displacement on the original pixel scale. Our contribution is a controlled comparison of reference-subtraction strength and selective estimation under synthetic domain shift.

## 2. Method

The input is a short constant-rate video, a first-frame target box, an optional static reference box and an image axis. The target displacement is the median accepted first-frame-to-current-frame Lucas–Kanade shift. We estimate the reference's displacement the same way, with robust regional medians and a forward–backward tracking check. The compensated trace is

$$d_i=u_i-wr_i,\quad 0\le w\le1,$$

where $u_i$ and $r_i$ are signed target and reference trajectories. The weight is constant within each clip. We estimate reference motion power after detrending and subtract a noise term obtained from two disjoint sets of corners. Forward–backward tracking residuals and disagreement with spatially distinct regions supply additional error terms. The continuous policy divides estimated reference signal power by signal-plus-error power. A binary policy uses full correction when signal power is at least four times error power. We compare both with weights zero and one. When the adaptive policies lack a valid reference, they use the uncompensated trace. The full policy reports a reference failure.

An automatic reference search tracks tiles outside a padded target box and minimizes the discrepancy to a robust background-motion consensus plus tracking-quality penalties. A Hann-window FFT estimates dominant frequency from signed displacement. A fixed-frequency sinusoidal fit estimates peak amplitude. Both use sampling derived from frame presentation timestamps.

To compare confidence strategies, we use the existing compensated LK and hybrid selectors with their frozen candidate probabilities. We fit monotonic probability recalibration on separate calibration clips and measure joint error at equal coverage, following selective-prediction methodology [6]. An independent logistic calibration estimates accuracy for the continuous policy.

## 3. Synthetic experiment

The analysis plan was committed before final evaluation. A 4× spatial grid contains the moving target and a textured background. A projective transform maps the whole scene through still, translational, rotational and changing-perspective camera trajectories. Exposure averages five images at sub-frame times. Surface and target geometry, lighting, noise, compression, exposure and moving background objects vary between blocks. The known commanded target displacement supplies synthetic ground truth.

We used 60 development clips, 144 calibration clips and 224 final clips from disjoint seeded scenes and different frequencies and frame rates. The final set comprised 48 vibrating scenes and eight stationary scenes, each with four paired camera trajectories. An estimate succeeds when frequency is within 0.25 Hz and peak amplitude within 20%. Rejections count as failures. We use scene-block bootstrap intervals and a paired block sign-randomization test. Absolute errors and trajectory RMSE are conditional on an estimate. Data, code, plots and the [frozen protocol](PHASE2_PROTOCOL.md) accompany this draft.

## 4. Results

| Compensation | Joint success / 192 | Frequency MAE (Hz) | Peak MAE (px) | False returns / 32 stationary controls |
|---|---:|---:|---:|---:|
| None | 29 | 4.309 | 0.764 | 23 |
| Full | 41 | 3.584 | 0.720 | 21 |
| Binary | 39 | 3.843 | 0.678 | 21 |
| Continuous | 45 | 3.333 | 0.461 | 22 |

The primary continuous-versus-full comparison had ten paired gains and six losses (two-sided block sign-randomization p = 0.424). On 133 clips with estimates from both methods, peak MAE was 0.449 px for continuous compensation and 0.725 px for full subtraction. The eight successes recovered under rotation disappeared when the spatial disagreement term was removed. In the pure translation condition, that ablation restored four successes. Median decode-and-analysis time rose from 126 ms to 341 ms for a three-second clip in independent CPU passes on a macOS ARM64 machine.

At 0.08 px, continuous compensation succeeded on 2/64 clips. Of its 40 returned estimates, 37 missed both tolerances and one missed amplitude only. Among 66 auto-selected references in scenes with moving background panels, 64 overlapped a panel by at least 50%. Those references had a mean subtraction weight of 0.819, demonstrating that the quality indicators can assign high weight to a coherent moving distractor.

Matched-coverage risks for gated Lucas–Kanade and hybrid selection were identical at 25% (78.6%) and differed by 0.9 percentage points at 50% (75.0% versus 75.9%). The hybrid selected phase correlation on nine clips and all nine failed the joint criterion. Recalibration reduced Brier scores from 0.679 to 0.221 for LK and from 0.667 to 0.219 for the hybrid among scored clips. Neither fit yielded well-separated probabilities on the final distribution. Detailed results, false detections, calibration bins and case IDs appear in the [technical report](PHASE2_REPORT.md).

![Paired results across camera conditions](../results/phase2/compensation.png)

## 5. Discussion

A static reference may be geometrically unsuitable even when its track is consistent. Rotation and perspective make image displacement vary across a frame. Shrinking the reference correction can reduce the error caused by an unsuitable translation model, while leaving residual camera motion when the translation correction was valid. This explains the observed trade-off without establishing a generally better estimator. The runtime cost and the high false-detection rate on controls also limit the method's practical use.

These experiments cover rendered scenes under one simulator, with high and low compression and global exposures. They omit lens distortion, rolling shutter, sensor-specific processing and 3D parallax. The paired intervals describe variation across synthetic scene blocks. The accuracy tolerances and operating thresholds require independent validation before use on physical recordings. Smartphone studies have used independent displacement instruments in laboratory settings [7]. A proposed follow-up uses synchronized video and displacement recordings to evaluate camera geometry, shutter settings and measurement uncertainty. The [planned protocol](SMARTPHONE_PROTOCOL.md) has not been executed.

## Data and code availability

The repository includes the simulator, frozen calibration, inference code, [per-clip outputs](../results/phase2/final.csv), runtime measurements and plot scripts. The README provides the commands for reproduction.

## References

1. S. Yoneyama and H. Ueda (2012). [Bridge deflection measurement using digital image correlation with camera movement correction](https://doi.org/10.2320/matertrans.I-M2011843). Materials Transactions, 53(2).
2. L. Luo, M. Q. Feng and Z. Y. Wu (2018). [Robust vision sensor for multi-point displacement monitoring of bridges in the field](https://doi.org/10.1016/j.engstruct.2018.02.014). Engineering Structures, 163, 255–266.
3. M. Liu, X. Wang, Z. Zhong and Y. Xiao (2026). [3-D DIC camera self-motion compensation based on automatic selection of reference features](https://doi.org/10.7510/jgjs.issn.1001-3806.2026.01.013). Laser Technology, 50(1), 99–107.
4. Y. Kong, S. Lee, Y. Miao, H. Nam, J. Y. Jeon and G. Park (2025). [Phase nonlinearity–weighted optical flow for enhanced full-field displacement measurement and vibration imaging](https://doi.org/10.1016/j.ymssp.2024.111933). Mechanical Systems and Signal Processing, article 111933.
5. N. Wadhwa, M. Rubinstein, F. Durand and W. T. Freeman (2013). [Phase-based video motion processing](https://doi.org/10.1145/2461912.2461966). ACM Transactions on Graphics, 32(4), article 80.
6. Y. Geifman and R. El-Yaniv (2017). [Selective classification for deep neural networks](https://papers.neurips.cc/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html). Advances in Neural Information Processing Systems.
7. R. Kromanis, Y. Xu, D. Lydon, J. Martinez del Rincon and A. Al-Habaibeh (2019). [Measuring structural deformations in the laboratory environment using smartphones](https://doi.org/10.3389/fbuil.2019.00044). Frontiers in Built Environment, 5, article 44.
