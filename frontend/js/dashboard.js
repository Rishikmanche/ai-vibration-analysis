/* Dashboard navigation and request lifecycle. */
let upload = null;
let objectUrl = null;
let pending = null;
let manifest = {};

for (const button of document.querySelectorAll(".nav-btn")) {
    button.onclick = () => {
        for (const nav of document.querySelectorAll(".nav-btn")) nav.classList.toggle("active", nav === button);
        for (const page of document.querySelectorAll(".page-section")) {
            page.classList.toggle("active", page.id === "page-" + button.dataset.page);
        }
        if (button.dataset.page === "historical") {
            video.pause();
            showExperiment();
        } else renderResults();
    };
}

function setStatus(text, error = false) {
    $("status").textContent = text;
    $("status").classList.toggle("error", error);
}

function invalidate() {
    pending?.abort();
    pending = null;
    result = null;
    $("analyze").disabled = false;
    $("download").disabled = true;
    setStatus("Ready to analyze.");
    renderResults();
}

function loadSource(file) {
    video.pause();
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    upload = file;
    objectUrl = file ? URL.createObjectURL(file) : null;
    if (file) $("sample").value = "";
    const name = $("sample").value;
    const sample = manifest[name];
    regions = sample ? {target: sample.target, reference: sample.reference} : {};
    editRegion("target");
    $("scale").value = "";
    $("axis").value = "y";
    $("method").value = "adaptive";
    $("source-name").textContent = file ? file.name : "Synthetic · " + (name === "shake" ? "Camera shake" : "Fixed camera");
    $("video-info").textContent = "";
    invalidate();
    $("analyze").disabled = true;
    setStatus("Loading video…");
    video.src = objectUrl ?? "/samples/" + name + ".mp4";
}

video.onloadeddata = () => {
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    $("camera-viewport").style.aspectRatio = canvas.width + " / " + canvas.height;
    seek.max = video.duration;
    $("video-info").textContent = canvas.width + " × " + canvas.height;
    $("analyze").disabled = false;
    drawCamera();
    if (upload) setStatus("Select a textured target on the first frame.");
    else analyzeVideo();
};
video.onerror = () => setStatus("Cannot preview this video. Use a browser-compatible MP4 or WebM.", true);
$("upload").onclick = () => $("video-file-input").click();
$("video-file-input").onchange = event => {
    if (event.target.files[0]) loadSource(event.target.files[0]);
    event.target.value = "";
};
$("sample").onchange = () => loadSource(null);
$("axis").onchange = $("scale").oninput = invalidate;
$("target").onclick = () => editRegion("target");
$("reference").onclick = () => editRegion("reference");
$("clear").onclick = () => {
    delete regions.reference;
    editRegion("target");
    invalidate();
};
$("method").onchange = renderResults;
window.onresize = renderResults;

async function analyzeVideo() {
    if (!regions.target) return setStatus("Drag over the target before analyzing.", true);
    if (!$("scale").checkValidity() || ($("scale").value && Number($("scale").value) <= 0)) {
        return setStatus("Enter a positive scale or leave it blank for pixels.", true);
    }
    invalidate();
    const controller = new AbortController();
    pending = controller;
    $("analyze").disabled = true;
    setStatus("Tracking motion and estimating frequency…");
    const body = new FormData();
    if (upload) body.set("file", upload);
    else body.set("sample", $("sample").value);
    body.set("axis", $("axis").value);
    if ($("scale").value) body.set("mm_per_px", $("scale").value);
    for (const [name, region] of Object.entries(regions)) body.set(name, JSON.stringify(region));
    try {
        const response = await fetch("/api/analyze", {method: "POST", body, signal: controller.signal});
        const data = await response.json();
        if (pending !== controller) return;
        if (!response.ok) throw Error(typeof data.detail === "string" ? data.detail : "Check your inputs.");
        if (data.width !== canvas.width || data.height !== canvas.height) throw Error("Video dimensions differ from preview.");
        result = data;
        const reference = data.reference ? "Selected reference" : "Background outside target";
        const info = data.frames + " frames · " + data.fps.toFixed(2) + " Hz sampling · " + reference;
        setStatus(Object.keys(data.measurements).length ? info : "No usable measurement. See method failures below.",
                  !Object.keys(data.measurements).length);
        renderResults();
    } catch (error) {
        if (pending === controller) setStatus(error.message, true);
    } finally {
        if (pending === controller) {
            pending = null;
            $("analyze").disabled = false;
        }
    }
}

$("analyze").onclick = analyzeVideo;
$("download").onclick = () => {
    const blob = new Blob([JSON.stringify(result, null, 2)], {type: "application/json"});
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "vibrasense-" + (result.sample ?? "upload") + ".json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
};

fetch("/samples/manifest.json").then(response => response.json()).then(data => {
    manifest = data;
    loadSource(null);
}).catch(() => setStatus("Cannot load the sample library.", true));
