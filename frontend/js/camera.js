/* First-frame region selection and playback-synchronized motion overlay. */
const video = document.getElementById("video");
const canvas = document.getElementById("camera-canvas");
const ctx = canvas.getContext("2d");
const seek = document.getElementById("seek");
const play = document.getElementById("play");
let regions = {};
let editing = "target";
let dragStart = null;

function editRegion(name) {
    editing = name;
    for (const id of ["target", "reference"]) {
        document.getElementById(id).classList.toggle("active", name === id);
    }
}

function point(event) {
    const rect = canvas.getBoundingClientRect();
    const coord = (v, length, pixels) => Math.round(Math.max(0, Math.min(1, v / length)) * pixels);
    return [coord(event.clientX - rect.left, rect.width, canvas.width),
            coord(event.clientY - rect.top, rect.height, canvas.height)];
}

canvas.onpointerdown = event => {
    if (!video.videoWidth || !event.isPrimary) return;
    canvas.setPointerCapture(event.pointerId);
    video.pause();
    video.currentTime = 0;
    dragStart = point(event);
    invalidate();
};
canvas.onpointermove = event => {
    if (!dragStart || !event.isPrimary) return;
    const [x, y] = point(event);
    const [x0, y0] = dragStart;
    regions[editing] = {x: Math.min(x, x0), y: Math.min(y, y0),
                         width: Math.abs(x - x0), height: Math.abs(y - y0)};
    drawCamera();
};
canvas.onpointerup = event => {
    canvas.onpointermove(event);
    dragStart = null;
    const box = regions[editing];
    if (box && Math.min(box.width, box.height) < 24) {
        delete regions[editing];
        setStatus("Draw a region at least 24 × 24 px.", true);
    }
    drawCamera();
};
canvas.onpointercancel = () => { dragStart = null; };

function drawCamera() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const time = video.currentTime;
    const frame = result ? Math.min(result.frames - 1, Math.round(time * result.fps)) : 0;
    const width = Math.max(1, canvas.width / 320);
    for (const [name, box] of Object.entries(regions)) {
        if (!box) continue;
        const target = name === "target";
        const color = target ? "#4effdf" : "#ffce5c";
        const key = target ? (activeMethod === "phase_relative" ? "phase" : "target") : "camera";
        const [dx, dy] = result?.tracks[key]?.[frame] ?? [0, 0];
        const x = box.x + dx, y = box.y + dy;
        ctx.lineWidth = width;
        ctx.strokeStyle = color;
        ctx.strokeRect(x, y, box.width, box.height);
        ctx.fillStyle = color;
        ctx.font = "bold " + 6 * width + "px system-ui";
        const label = target ? "Target" : "Reference";
        const textWidth = ctx.measureText(label).width;
        ctx.fillRect(x, y - 10 * width, textWidth + 6 * width, 10 * width);
        ctx.fillStyle = "#101a20";
        ctx.fillText(label, x + 3 * width, y - 3 * width);
        if (!measurement) continue;
        ctx.fillStyle = color;
        for (const [px, py] of result.corners[key] ?? []) {
            ctx.beginPath();
            ctx.arc(px + dx, py + dy, width, 0, 2 * Math.PI);
            ctx.fill();
        }
    }
    if (measurement && document.getElementById("magnify").checked) {
        const {x, y, width: w, height: h} = regions.target;
        const offset = measurement.relative_px[frame] * 8;
        const cx = x + w / 2, cy = y + h / 2;
        ctx.strokeStyle = "#ff6b35";
        ctx.lineWidth = width * 2;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(cx + (result.axis === "x" ? offset : 0), cy + (result.axis === "y" ? offset : 0));
        ctx.stroke();
        ctx.fillStyle = "#ff6b35";
        ctx.beginPath();
        ctx.arc(cx + (result.axis === "x" ? offset : 0), cy + (result.axis === "y" ? offset : 0),
                width * 3, 0, 2 * Math.PI);
        ctx.fill();
    }
    seek.value = time;
    document.getElementById("time").textContent = time.toFixed(2) + " s";
    drawSignal(time);
}

play.onclick = () => video.paused ? video.play() : video.pause();
video.onplay = () => {
    play.textContent = "Ⅱ";
    play.ariaLabel = "Pause video";
};
video.onpause = () => {
    play.textContent = "▶";
    play.ariaLabel = "Play video";
};
seek.oninput = () => { video.currentTime = Number(seek.value); };
video.onseeked = drawCamera;
document.getElementById("magnify").onchange = drawCamera;

function playback() {
    drawCamera();
    if (!video.paused) video.requestVideoFrameCallback(playback);
}
video.onplaying = playback;
