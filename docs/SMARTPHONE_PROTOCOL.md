# Planned smartphone validation with independent displacement measurement

**Status:** proposed protocol. No physical recordings or measurements were collected for Phase 2.

## Apparatus and calibration

- Mount a phone on a rigid tripod facing a small textured target on a laboratory shaker or a constrained translation stage. Record video using the main RGB camera. Place a separate stationary, textured reference beside the target, attached to the lab frame and at approximately the same depth. Include a second distant reference as a deliberate geometry stress condition.
- Aim a calibrated laser displacement sensor at the target in its direction of motion. An LVDT on the stage is an alternative. Acquire the displacement and trigger channels on one clock at 1 kHz or more. Check the sensor's stated noise, range and bandwidth against the smallest requested motion using measured static baselines. The shaker command sets the trial condition. The independent sensor supplies the reference signal.
- Mount an in-plane ruler or calibrated dot spacing beside the target. Fit millimetres per pixel and its uncertainty across several marked distances. Check lens distortion and scale variation across the target's allowed range. Report the uncertainty of both instruments, and mark an amplitude condition as below the reference instrument's resolution if appropriate.
- Lock focus, exposure and white balance where supported. Disable electronic stabilization and frame interpolation when the phone permits it. Record the device, camera mode, advertised rate, measured presentation times, exposure setting, distance, lighting, mount, format, compression and stabilization state. Retain the original video. Slow-motion playback metadata can differ from acquisition timing, so verify timing with a clock-driven optical marker.
- Place a sync LED in view and log its electrical trigger alongside the displacement channel. Use a pulse train near the start and end to estimate offset and drift between the clocks. Mask the LED from all analysis regions. Preserve the raw data, fitted sync model, its residual and the number of usable pulses.

This design follows laboratory comparisons of smartphone image measurements with independent instruments and camera-based displacement experiments with laser references. [Smartphone laboratory measurements](https://doi.org/10.3389/fbuil.2019.00044) · [Laser-referenced camera measurements](https://doi.org/10.3390/s150716557)

## Trials and held-out split

Use a mounted optical target, continuous sine excitation and randomized condition order. Start with two or more rates, such as nominal 60 and 120 fps if the device supports them. Select frequencies within the verified capture and sensor bandwidth, for example 3, 8 and 15 Hz, with at least ten cycles per analysis window. Set requested peaks using the fitted scale to approximate 0.08, 0.35 and 1.4 px. Adjust only during commissioning to stay within sensor capability. Measure actual peak on every trial.

Pair no-camera-motion and controlled mount-motion takes by specimen, illumination, frequency, amplitude and exposure. Use a separate repeatable mount motion source, and save the stationary background or an independent camera-observation channel if available. Add a moving object away from the target on some otherwise paired runs to test automatic reference selection. Record a stationary-target control for every camera condition. Treat deliberate blur, room vibration and mount interference as measured or logged conditions.

Use initial commissioning takes to verify timing, sensor range and calibration. Reserve separate calibration takes for threshold transfer. Reserve at least one later session with new mount placements and untouched videos for the final test. Keep repeats and camera conditions for the same specimen/setup together in one split, use at least three independent repeats per declared test cell, and publish the randomized schedule and all trial statuses. Freeze ROIs or their selection rules and algorithm configuration before inspecting final reference channels.

## Analysis and reporting

1. Decode original presentation times and apply the recorded synchronization map. Resample the independent displacement at video sample times for trace comparison. Preserve the original sensor-rate data for reference frequency and amplitude estimation. Exclude transients using fixed clock windows common to all methods.
2. Compare measured frequency, peak amplitude, signed trace RMSE and phase lag to the independent sensor. For known exposure times, compute a second reference trace integrated over each exposure window. Keep instantaneous amplitude as the primary endpoint.
3. Use the Phase 2 joint tolerances as a secondary comparability measure. Report uncertainty in the physical units, the raw failure count, selective risk and false periodic estimates on stationary controls. Evaluate fixed thresholds before any optional real-data recalibration. Document any sample-timing rejection, corrupted file, setup failure or instrument-limit flag in the manifest and include it in the accounting.
4. Bootstrap or otherwise pair by independent setup session. State how camera motion, synchronization uncertainty, sensor noise, geometric scale, exposure, rolling shutter and optical distortion limit the conclusions.

Archive original clips, reference time series, trigger channels, calibration images and software revision. A per-take manifest should include the device/setup/session identifier, trial ID, split, target/reference boxes, sensor and scale metadata, nominal and measured video rate, exposure, camera-motion condition, known sync pulses, and exclusion or failure reason. No physical accuracy or certification claim follows until these data have been collected and reviewed.
