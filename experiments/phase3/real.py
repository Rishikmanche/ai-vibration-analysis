"""Independent sensor checks on the public CAMELOT and Zhang et al. records.

The CAMELOT comparison is a frequency check on matched impact tests. The
low-frequency shaker is an out-of-domain timing and motion diagnostic.
"""
import argparse
from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import av
import cv2
import numpy as np
from scipy.signal import detrend, lombscargle

from backend.adaptive import calibration, select
from backend.compensation import analyze_compensation
from backend.geometry import analyze_geometry
from backend.stabilizer import TrackingError
from backend.vision import Region, analyze
from .download import MEMBERS
from .evaluate import evidence, null_rank_p, tone, write_csv

SOURCES = {m.name: m.filename for m in MEMBERS}
DEFAULT_ROOT = Path("tmp/phase3-real")
OUT = Path("tmp/phase3-external")


def sensor_samples(path, sheet):
    """Read only the 12,288 numeric rows identified by the authors' import script."""
    values = []
    with ZipFile(path) as workbook, workbook.open(f"xl/worksheets/sheet{sheet}.xml") as stream:
        for _, element in ET.iterparse(stream, events=("end",)):
            if not element.tag.endswith("}row"):
                continue
            number = int(element.attrib["r"])
            if number > 12303:
                break
            if number >= 16:
                row = [float(cell.find("{*}v").text) for cell in element.findall("{*}c")]
                if len(row) != 14:
                    raise ValueError(f"Nonrectangular sensor row {number}")
                values.append(row)
            element.clear()
    data = np.array(values)
    if data.shape != (12288, 14) or not np.allclose(np.diff(data[:, 0]), .005):
        raise ValueError("Unexpected sensor shape or acquisition rate.")
    return data


def sensor_frequency(data):
    """Select the first 10 s after the hammer peak and pool the six Y channels."""
    hit = np.argmax(abs(data[:, -1]))
    segment = data[hit:hit+2000, 2:13:2]
    if len(segment) != 2000:
        raise ValueError("Insufficient post-impact sensor samples.")
    signal = detrend(segment, axis=0) * np.hanning(len(segment))[:, None]
    frequency = np.fft.rfftfreq(8*len(signal), .005)
    power = np.sum(abs(np.fft.rfft(signal, n=8*len(signal), axis=0))**2, axis=1)
    band = (frequency >= .75) & (frequency <= 11.25)
    peak = frequency[band][np.argmax(power[band])]
    return float(data[hit, 0]), float(peak)


def frames(path):
    with av.open(str(path)) as source:
        stream = source.streams.video[0]
        stream.codec_context.thread_count = 1
        for frame in source.decode(stream):
            if frame.pts is None or frame.is_corrupt:
                raise ValueError("Bad frame timing or corrupt picture.")
            yield frame


def excerpt(path, output, start, duration):
    """Copy the 25 Hz source luminance losslessly and verify the frame cadence."""
    times = []
    with av.open(str(output), "w") as destination:
        stream = destination.add_stream("ffv1", rate=25)
        codec = stream.codec_context
        codec.pix_fmt = "gray"
        codec.thread_count = 1
        for frame in frames(path):
            if frame.time < start:
                continue
            if frame.time >= start + duration:
                break
            if not times:
                codec.width, codec.height = frame.width, frame.height
            times.append(frame.time)
            gray = frame.reformat(format="gray")
            gray.pts = round((frame.time - times[0])*25)
            gray.time_base = Fraction(1, 25)
            for packet in stream.encode(gray):
                destination.mux(packet)
        for packet in stream.encode():
            destination.mux(packet)
    if len(times) < 240 or np.max(np.abs(np.diff(times) - .04)) > .001:
        raise ValueError("Unexpected CAMELOT video cadence or duration.")
    return times


def inspect(path, root, name):
    """Provide a first image and candidate impact times without consulting sensor frequencies."""
    first = next(frames(path))
    first.to_image().save(root / f"{name}-frame.png")
    # Rank candidate impact frames by coarse motion away from the image borders.
    activity = []
    previous = None
    for frame in frames(path):
        small = cv2.resize(frame.to_ndarray(format="gray"), (320, 180), interpolation=cv2.INTER_AREA)
        if previous is not None:
            activity.append((float(cv2.absdiff(small, previous).mean()), frame.time))
        previous = small
    print(name, "largest interframe changes (intensity levels, seconds)", sorted(activity, reverse=True)[:8])


def evaluate_video(path, target, reference, model):
    """Apply the recorded methods with no sensor input or frequency constraint from the data."""
    outputs = {}
    for source, operation in (("phase1", analyze), ("phase2", analyze_compensation),
                              ("phase3", analyze_geometry)):
        try:
            result = operation(str(path), target, reference=reference, axis="x")
        except TrackingError as exc:
            outputs[source] = {"failure": str(exc)}
            continue
        results = {k: {"frequency_hz": v["frequency_hz"], "peak_px": v["amplitude_px"]}
                   for k, v in result["measurements"].items()}
        outputs[source] = {"estimates": results, "errors": result["errors"], "frames": result["frames"],
                           "fps": result["fps"], "elapsed_ms": result["elapsed_s"]*1000}
        if source == "phase1":
            outputs[source]["selection"] = select(result, calibration())
        if source == "phase3" and "adaptive" in result["traces_px"]:
            diagnostic = result["diagnostics"]["adaptive"]
            candidate = tone(result["grid_s"], result["traces_px"]["adaptive"])
            statistic = evidence(candidate, diagnostic["validation_error_px"])
            p = null_rank_p(statistic, model["adaptive_gated"]["null_maxima"])
            outputs[source]["adaptive_scan"] = {"frequency_hz": candidate["frequency_hz"],
                                                "peak_px": candidate["amplitude_px"],
                                                "model": diagnostic["model_counts"],
                                                "synthetic_rank": p, "passes_synthetic_threshold": p <= .1}
    return outputs


def comparison(root, out, selection):
    model = json.loads(Path("results/phase3/calibration.json").read_text())
    cases = []
    rows = []
    for index, key in enumerate(("first", "second"), 1):
        config = selection[key]
        target, reference = Region(*config["target"]), Region(*config["reference"])
        with TemporaryDirectory() as temp:
            clip = Path(temp)/"decay.mkv"
            times = excerpt(root/SOURCES[key], clip, config["start_s"], 10.)
            results = evaluate_video(clip, target, reference, model)
        hit, sensor = sensor_frequency(sensor_samples(root/SOURCES["impulsive"], index))
        cases.append({"test": key, "source": SOURCES[key], "target": config["target"],
                      "reference": config["reference"], "start_s": times[0], "last_s": times[-1],
                      "frames": len(times), "capture_fps": (len(times)-1)/(times[-1]-times[0]),
                      "sensor_impact_s": hit, "sensor_hz": sensor, "results": results})
        for phase, result in results.items():
            if "failure" in result:
                rows.append({"test": key, "phase": phase, "method": "all", "sensor_hz": sensor,
                             "frequency_hz": None, "absolute_error_hz": None, "reason": result["failure"]})
                continue
            for method in sorted(result["estimates"].keys() | result["errors"].keys()):
                freq = result["estimates"].get(method, {}).get("frequency_hz")
                rows.append({"test": key, "phase": phase, "method": method, "sensor_hz": sensor,
                             "frequency_hz": freq, "absolute_error_hz": abs(freq-sensor) if freq else None,
                             "reason": result["errors"].get(method, "")})
            if phase == "phase3" and "adaptive_scan" in result:
                scan = result["adaptive_scan"]
                freq = scan["frequency_hz"]
                rows.append({"test": key, "phase": phase, "method": "adaptive_scan", "sensor_hz": sensor,
                             "frequency_hz": freq, "absolute_error_hz": abs(freq-sensor), "reason": ""})
                accepted = scan["passes_synthetic_threshold"]
                rows.append({"test": key, "phase": phase, "method": "adaptive_gated", "sensor_hz": sensor,
                             "frequency_hz": freq if accepted else None,
                             "absolute_error_hz": abs(freq-sensor) if accepted else None,
                             "reason": "" if accepted else "Stationary-null gate"})
    write_csv(out/"real-frequency.csv", rows)
    (out/"real-camelot.json").write_text(json.dumps(cases, indent=2, allow_nan=False)+"\n")


def shaker(root, out):
    """Check timing and the low-frequency marker-scale response on the frontal video."""
    video = root / SOURCES["zhang-front"]
    sensor = np.loadtxt(root/SOURCES["zhang-sensor"], skiprows=4)
    times = []
    distances = []
    frame_times = []
    # First-frame checker corners, chosen on appearance before evaluating the signal.
    first = None
    for frame in frames(video):
        frame_times.append(frame.time)
        gray = frame.to_ndarray(format="gray")
        if first is None:
            first = gray
            offset = np.float32([940, 500])
            points = cv2.goodFeaturesToTrack(first[500:635, 940:1080], 40, .01, 9)
            points = points.reshape(-1, 2) + offset
        following, valid, _ = cv2.calcOpticalFlowPyrLK(first, gray, points, None, winSize=(21, 21), maxLevel=2)
        back, status, _ = cv2.calcOpticalFlowPyrLK(gray, first, following, None, winSize=(21, 21), maxLevel=2)
        keep = (status.ravel() == 1) & (valid.ravel() == 1) & (np.linalg.norm(back-points, axis=1) < .75)
        if keep.sum() < 6:
            continue
        initial = points[keep] - np.mean(points[keep], axis=0)
        measured = following[keep] - np.mean(following[keep], axis=0)
        distances.append(float(np.sum(measured*initial)/np.sum(initial**2) - 1))
        times.append(float(frame.time))
    times = np.asarray(times)
    interval = np.diff(frame_times)
    frequency = np.arange(.015, .25, .00025)
    periodogram = lombscargle(times, detrend(distances), 2*np.pi*frequency)
    f_camera = float(frequency[np.argmax(periodogram)])
    signal = detrend(sensor[:, 5])
    freq = np.fft.rfftfreq(8*len(signal), .001)
    power = abs(np.fft.rfft(signal*np.hanning(len(signal)), n=8*len(signal)))
    sensor_peak = float(freq[np.argmax(power)])
    results = {"frames_decoded": len(frame_times), "frames_used": len(times),
               "first_time_s": float(times[0]), "last_time_s": float(times[-1]),
               "interval_min_s": float(interval.min()), "interval_max_s": float(interval.max()),
               "sensor_record_s": len(sensor)/1000, "sensor_peak_hz": sensor_peak,
               "scale_peak_hz": f_camera, "abs_error_hz": abs(f_camera-sensor_peak)}
    try:
        analyze(str(video), Region(940, 500, 140, 135), axis="x", methods=("lk_raw",))
    except TrackingError as exc:
        results["original_failure"] = str(exc)
    (out/"real-shaker.json").write_text(json.dumps(results, indent=2, allow_nan=False)+"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("inspect", "camelot", "shaker"))
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    args.out.mkdir(exist_ok=True, parents=True)
    if args.mode == "inspect":
        for key in ("first", "second"):
            inspect(args.root/SOURCES[key], args.out, key)
    elif args.mode == "camelot":
        selection = json.loads(Path("experiments/phase3/regions.json").read_text())
        comparison(args.root, args.out, selection)
    else:
        shaker(args.root, args.out)


if __name__ == "__main__":
    main()
