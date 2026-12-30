# Publication readiness

**Current status** · Independent research manuscript and reproducible software, suitable for a portfolio and technical review. The evidence supports a controlled comparison of camera-motion models and an analysis of false detections. The study is too small for a general claim about measurement accuracy or reliability in field settings.

## Evidence a reviewer can reproduce

The protocol and calibrated detector were committed before the final synthetic run. The repository includes all trial rows, model parameters, uncertainty calculations and the plotting code. The comparison includes fixed affine and projective models, manual translation, reliability weighting, local motion, and the earlier hybrid. The main negative result is that rejecting false alarms also removed almost all of the correct detections. The few retained clips came from three moving scenes. The paper reports the number of independent blocks and the interval on the false-alarm rate.

The external recordings are a small feasibility check. They cover a laboratory frame with two configurations and a different slow-motion regime. They cannot establish generalization across instruments, structures or recording environments. Two impact tests can establish frequency agreement under specified conditions, with limited evidence about the distribution of physical errors.

## Gaps before a journal submission

- The synthetic setup uses one generator family. An independent renderer, variations in frame readout and optics, and recordings from multiple structures would help isolate effects of compression and texture.
- The camera model assumes planar or locally affine motion. The parallax proxy does not reproduce a calibrated three-dimensional scene.
- Twelve stationary blocks give wide uncertainty on rare false alarms. A larger independent set with moving backgrounds and true stationary objects would make that estimate more informative.
- Physical amplitude accuracy requires independent spatial calibration, synchronized sensor residuals and an uncertainty budget. The current real-data comparison is frequency-only.
- The runtime study contains ten isolated passes per method on one machine. A broader timing study should specify processors, decoders and repeat variability.
- The repository needs an explicit software license before an open-source software publication. The public source datasets have their own attribution terms. A submission would also need an author review of the manuscript, citation audit, and disclosure of AI assistance under the venue's policy.

## Potential venues

- **IMAC, Society for Experimental Mechanics.** The best fit for a focused structural-dynamics case study. A submission could highlight when camera correction generates spurious resonances and show sensor-backed examples. Check the current call and presentation requirements. [Conference scope](https://sem.org/imac)
- **Measurement.** A plausible future target if the work adds metrological uncertainty and stronger physical validation. Its scope emphasizes measurement science and performance evaluation. [Journal scope](https://www.sciencedirect.com/journal/measurement)
- **Mechanical Systems and Signal Processing.** A stretch target. The manuscript would need a deeper technical contribution and broader experimental evidence for its signal processing claims. [Journal scope](https://www.sciencedirect.com/journal/0888-3270)
- **Journal of Open Source Software.** A possible software route after clarifying licensing, scholarly effort and reuse by other researchers. The paper would need to focus on the reusable analysis library. Check the current rules on web applications, software scope and AI disclosure. [Editorial policies](https://joss.theoj.org/about)

This is a venue assessment. No submission, acceptance, peer review or institutional approval is represented.
