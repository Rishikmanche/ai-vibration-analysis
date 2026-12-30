# VibraSense AI · Independent computer vision research

**Rishik Manche** · Research portfolio summary for a computer science graduate application

I investigated how a monocular camera can distinguish structural vibration from apparent motion caused by the camera itself. I developed a CPU-based video analysis prototype and a reproducible benchmark for comparing Lucas–Kanade tracking, reference subtraction, affine and projective compensation, and selective vibration detection. I used separate development, calibration and final synthetic scenes, and checked the analysis against public recordings with independent physical sensors.

The most instructive result came from stationary controls. My adaptive geometric method returned 11 false vibration estimates on 60 stationary clips, compared with 35 for manual translation. A detector calibrated on independent stationary scenes eliminated all 32 false returns from the corresponding ungated scan, but accepted only eight of 135 vibrating clips. All eight met the joint accuracy criterion. This result changed how I interpret high accuracy on accepted samples. A detector can appear precise while missing most of the motion it is intended to measure.

In two public CAMELOT laboratory recordings, reference-subtracted tracking estimated the dominant frequency within 0.016 Hz of the accelerometer peaks. The detector rejected both responses. That contrast motivated my interest in how uncertainty estimates change when a vision algorithm moves from simulation to physical measurements. The project includes the code, raw trial tables, paired uncertainty analysis, Linux CI, manuscript and an interactive dashboard.

[Source and reproducibility instructions](../README.md) · [Manuscript](../output/pdf/vibrasense.pdf) · [Phase 3 report](PHASE3_REPORT.md)
