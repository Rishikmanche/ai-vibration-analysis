/* Native canvas plots, with a cursor linked to video playback. */
const $ = id => document.getElementById(id);
const labels = {
    lk_raw: "Raw optical flow",
    lk_relative: "Lucas–Kanade",
    phase_relative: "Phase correlation",
    adaptive: "Adaptive",
    no_gate: "Adaptive without gate",
    equal_mix: "Equal blend"
};
let result = null;
let measurement = null;
let activeMethod = null;

function plot(id, values, duration, unit, cursor) {
    const chart = $(id);
    const c = chart.getContext("2d");
    const w = chart.clientWidth, h = chart.clientHeight;
    if (!w) return;
    const dpr = window.devicePixelRatio;
    if (chart.width !== Math.round(w * dpr) || chart.height !== Math.round(h * dpr)) {
        chart.width = Math.round(w * dpr);
        chart.height = Math.round(h * dpr);
    }
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    c.clearRect(0, 0, w, h);
    if (!values) return;
    const signal = id === "resonance-chart";
    const peak = Math.max(...values.map(Math.abs));
    const low = signal ? -peak : 0;
    const left = 50, right = w - 19, top = 12, bottom = h - 24;
    const x = v => left + (right - left) * v / duration;
    const y = v => bottom - (bottom - top) * (v - low) / (peak - low);
    c.font = "11px ui-monospace, monospace";
    c.fillStyle = "#626679";
    c.strokeStyle = "#e6e6ee";
    c.lineWidth = 1;
    c.textAlign = "right";
    for (let i = 0; i <= 4; i++) {
        const v = low + (peak - low) * i / 4;
        c.fillText(Number(v.toPrecision(3)).toString(), left - 7, y(v) + 4);
        c.beginPath();
        c.moveTo(left, y(v));
        c.lineTo(right, y(v));
        c.stroke();
    }
    c.textAlign = "center";
    for (let i = 0; i <= 4; i++) {
        const v = duration * i / 4;
        c.fillText(Number(v.toFixed(2)) + (i === 4 ? " " + unit : ""), x(v), h - 6);
    }
    c.strokeStyle = signal ? "#5145d3" : "#007f78";
    c.lineWidth = 1.65;
    c.beginPath();
    values.forEach((v, i) => c.lineTo(x(i * duration / (values.length - 1)), y(v)));
    c.stroke();
    if (cursor !== undefined) {
        c.strokeStyle = "#ed7c3c";
        c.lineWidth = 1.3;
        c.beginPath();
        c.moveTo(x(Math.min(cursor, duration)), top);
        c.lineTo(x(Math.min(cursor, duration)), bottom);
        c.stroke();
    }
}

function drawSignal(time) {
    const scale = result?.mm_per_px ?? 1;
    plot("resonance-chart", measurement?.signal_px.map(v => scale * v), result?.grid_s.at(-1), "s", time);
}

function renderResults() {
    const adaptive = $("method").value === "adaptive";
    const decision = result?.adaptive;
    activeMethod = adaptive ? decision?.chosen : $("method").value;
    measurement = adaptive && !decision?.accepted ? null : result?.measurements[activeMethod];
    const score = decision?.scores[activeMethod];
    const unit = result?.unit;
    $("frequency").textContent = measurement ? measurement.frequency_hz.toFixed(3) + " Hz" : "—";
    $("amplitude").textContent = measurement ? measurement.amplitude.toPrecision(3) + " " + unit : "—";
    $("confidence").textContent = score == null ? "—" : Math.min(99.9, score * 100).toFixed(1) + "%";
    $("download").disabled = !result || !Object.keys(result.measurements).length;
    const truth = result?.ground_truth;
    $("truth").hidden = !truth;
    if (truth) {
        const error = measurement ? " · Error " + Math.abs(measurement.frequency_hz - truth.frequency_hz).toFixed(4) + " Hz" : "";
        $("truth").textContent = "Synthetic truth  " + truth.frequency_hz.toFixed(2) + " Hz · " +
            truth.amplitude_px + " px" + error;
    }
    $("signal-label").textContent = measurement ? "Detrended · " + unit : "Detrended";
    $("fft-label").textContent = measurement ? "Hann · " + unit + " · Δf " + result.bin_hz.toFixed(3) + " Hz" : "Hann window";
    const scale = result?.mm_per_px ?? 1;
    const spectrum = measurement?.spectrum_px.map(v => v * scale);
    plot("fft-chart", spectrum, spectrum && result.bin_hz * (spectrum.length - 1), "Hz");
    $("quality").textContent = "Confidence estimates joint accuracy on synthetic data.";
    if (result) {
        const note = adaptive ? "Selected " + labels[activeMethod] + " · " : "";
        if (measurement) {
            $("quality").textContent = note + (score == null ? "Uncorrected image motion." :
                "Confidence estimates the chance of ≤0.25 Hz and ≤20% peak error on synthetic data.");
        } else {
            $("quality").textContent = adaptive ? (activeMethod ? "Estimate withheld below 60% confidence." :
                "No usable relative track. See method failures below.") : result.errors[activeMethod];
        }
    }
    $("runtime").textContent = result ? result.processing_fps.toFixed(0) + " fps · all methods" : "";
    $("comparison").replaceChildren();
    for (const [name, value] of Object.entries(result?.measurements ?? {})) {
        const row = $("comparison").insertRow();
        const quality = name === "phase_relative" ? "Response " + value.tracking_quality.toFixed(2) :
            (value.tracking_quality * 100).toFixed(0) + "% inliers";
        for (const cell of [labels[name], value.frequency_hz.toFixed(3) + " Hz",
            value.amplitude.toPrecision(3) + " " + unit, value.residual_rms.toPrecision(3) + " " + unit, quality]) {
            row.insertCell().textContent = cell;
        }
    }
    for (const [name, error] of Object.entries(result?.errors ?? {})) {
        const row = $("comparison").insertRow();
        row.insertCell().textContent = labels[name];
        const cell = row.insertCell();
        cell.colSpan = 4;
        cell.textContent = error;
    }
    drawCamera();
}

async function showExperiment() {
    if ($("benchmark").rows.length) return;
    const response = await fetch("/api/benchmark");
    if (!response.ok) {
        $("reliability").textContent = "Benchmark results unavailable.";
        return;
    }
    const report = await response.json();
    $("robustness").src = "/results/robustness.png";
    $("robustness").hidden = false;
    for (const [name, m] of Object.entries(report.methods)) {
        const row = $("benchmark").insertRow();
        for (const cell of [labels[name], m.successes + " / " + m.clips, m.clips - m.estimates,
            m.frequency_mae_hz.toFixed(3), m.peak_mae_px.toFixed(3), m.median_processing_fps?.toFixed(0) ?? "—"]) {
            row.insertCell().textContent = cell;
        }
    }
    const {brier, ece, n} = report.reliability;
    $("reliability").textContent = "Before gating, " + n + " scored clips · Brier " + brier.toFixed(3) +
        " · calibration error " + ece.toFixed(3) + " · " + report.methods.adaptive.static_detections +
        " false detections in " + report.methods.adaptive.static_controls + " stationary controls.";
}
