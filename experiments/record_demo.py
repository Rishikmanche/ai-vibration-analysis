"""Record a captioned, silent 90-second walk-through of the local dashboard."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import av
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8000/dashboard"
OUTPUT = Path("tmp/vibrasense-demo.webm")


def record(page):
    page.goto(URL)
    page.locator("#download:enabled").wait_for()
    page.evaluate("""() => {
        const caption = document.createElement('div');
        caption.id = 'caption';
        caption.style.cssText = 'position:fixed;bottom:0;left:0;right:0;background:#17172e;' +
            'color:white;text-align:center;padding:18px;font: 20px system-ui;z-index:2000';
        document.body.append(caption);
    }""")
    start = monotonic()

    def show(text, until):
        page.locator("#caption").evaluate("(el, text) => el.textContent = text", text)
        page.wait_for_timeout(max(0, (until - (monotonic() - start)) * 1000))

    page.locator("#play").click()
    show("VibraSense AI · Synthetic target at 7.2 Hz with 2.2 Hz camera shake.", 9)
    show("The cyan region follows the target. The amber reference estimates camera motion.", 18)
    show("The orange marker exaggerates relative displacement 8×. The plots use the original scale.", 27)
    page.locator("#method").select_option("lk_raw")
    show("Raw optical flow locks onto the camera. Its dominant frequency is about 2.2 Hz.", 36)
    page.locator("#method").select_option("lk_relative")
    show("Subtracting the reference trajectory reveals the target’s 7.2 Hz peak.", 45)
    page.locator("#method").select_option("phase_relative")
    show("Phase correlation estimates motion from the same crop by Fourier registration.", 54)
    page.locator("#method").select_option("adaptive")
    show("The selector compares predicted accuracy and withholds estimates below 60%.", 62)
    page.locator("#sample").select_option("steady")
    page.locator("#download:enabled").wait_for()
    page.locator("#play").click()
    show("This second synthetic sample runs at 48 fps. Sampling comes from frame timestamps.", 71)
    page.locator("#nav-historical").click()
    page.locator("#benchmark tr").last.wait_for()
    show("Held-out synthetic clips test accuracy, rejection and CPU speed across six methods.", 81)
    show("Confidence is fitted on synthetic data. Real measurements require independent validation.", 90)


def trim(source, destination):
    """Remove Playwright's trailing frames without recompressing the recording."""
    with av.open(str(source)) as video, av.open(str(destination), "w") as output:
        stream = video.streams.video[0]
        target = output.add_stream_from_template(stream)
        for packet in video.demux(stream):
            if packet.pts is None or packet.pts * packet.time_base >= 90:
                break
            packet.stream = target
            output.mux(packet)


def main():
    OUTPUT.parent.mkdir(exist_ok=True)
    with TemporaryDirectory() as directory, sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome")
        size = {"width": 1366, "height": 1000}
        context = browser.new_context(viewport=size, record_video_dir=directory, record_video_size=size)
        page = context.new_page()
        video = page.video
        record(page)
        context.close()
        recording = Path(directory) / "recording.webm"
        video.save_as(recording)
        browser.close()
        trim(recording, OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    main()
