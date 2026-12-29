"""Generate synthetic test-rig videos with independently specified motion."""
from dataclasses import asdict, dataclass
from functools import lru_cache
import json
from pathlib import Path

import av
import cv2
import numpy as np

from backend.vision import Region

SAMPLES = Path(__file__).resolve().parents[1] / "frontend" / "samples"


@dataclass(frozen=True)
class Case:
    frequency_hz: float
    amplitude_px: float
    lighting: str = "normal"
    noise_sd: int = 0
    camera: str = "still"
    seed: int = 17
    fps: int = 30
    seconds: int = 4
    size: int = 1
    blur_px: int = 1

    @property
    def target(self):
        return Region(*(v * self.size for v in (106, 61, 108, 58)))

    @property
    def reference(self):
        return Region(*(v * self.size for v in (246, 48, 52, 84)))


def motion(case):
    """Ground truth in output pixels, evaluated before quantization and encoding."""
    rng = np.random.default_rng(case.seed)
    t = np.arange(case.seconds * case.fps) / case.fps
    phase = rng.uniform(-np.pi, np.pi)
    displacement = case.amplitude_px * np.sin(2 * np.pi * case.frequency_hz * t + phase)
    camera = np.zeros((len(t), 2))
    if case.camera == "shake":
        camera[:, 0] = 1.5 * np.sin(2 * np.pi * 1.1 * t)
        camera[:, 1] = 2.0 * np.sin(2 * np.pi * 2.2 * t + 0.53)
    elif case.camera == "jitter":
        camera = rng.normal(0, 0.6, camera.shape)
        camera[:, 1] += 1.2 * np.sin(2 * np.pi * 1.6 * t)
    return t, displacement, camera


@lru_cache(maxsize=8)
def rig(size, seed):
    """Build a stationary fixture and a separate moving plate at 4× output resolution."""
    rng = np.random.default_rng(seed)
    s = 4 * size
    h, w = 180 * s, 320 * s
    y, x = np.mgrid[:h, :w].astype(np.float32) / s
    light = 1.1 - 0.45 * ((x - 115) ** 2 + (y - 45) ** 2) / 42000
    background = np.full((h, w, 3), (73, 63, 53), np.uint8)
    plate = np.zeros_like(background)

    def box(img, x, y, width, height, color):
        cv2.rectangle(img, (x*s, y*s), ((x+width)*s, (y+height)*s), color, -1)

    def disk(img, x, y, r, color):
        cv2.circle(img, (x*s, y*s), int(r*s), color, -1, cv2.LINE_AA)

    def screw(img, x, y):
        disk(img, x, y + 1, 5, (19, 17, 16))
        disk(img, x, y, 4.7, (160, 164, 166))
        disk(img, x, y, 4, (111, 118, 124))
        disk(img, x, y, 2.6, (41, 40, 38))
        cv2.line(img, ((x-2)*s, (y+1)*s), ((x+2)*s, (y-1)*s), (85, 82, 79), s)

    for i in range(6, 320, 12):
        for j in range(5, 180, 12):
            disk(background, i, j+1, 2.4, (107, 97, 88))
            disk(background, i, j, 2.4, (30, 24, 19))
    for j in (33, 133):
        box(background, 0, j, 320, 14, (29, 25, 22))
        for k in range(1, 12):
            box(background, 0, j+k, 320, 1, (105+k*4, 99+k*4, 92+k*4))
        box(background, 0, j+4, 320, 3, (45, 44, 44))
        for i in range(10, 320, 6):
            box(background, i, j+8, 1, 4 if i % 30 == 10 else 2, (55, 52, 50))
    for i in (31, 245):
        box(background, i-2, 40, 52, 103, (24, 20, 17))
        box(background, i, 41, 48, 98, (157, 155, 147))
        box(background, i+1, 43, 46, 95, (105, 100, 94))
        for j in (52, 128):
            screw(background, i+9, j)
            screw(background, i+39, j)
        box(background, i+6, 67, 36, 46, (39, 37, 36))
        for a in range(4):
            for b in range(5):
                if (a+b) % 2 == 0:
                    box(background, i+8+a*8, 70+b*8, 8, 8, (225, 225, 217))

    box(plate, 87, 49, 146, 82, (21, 19, 16))
    box(plate, 89, 50, 142, 78, (54, 193, 242))
    box(plate, 90, 51, 140, 76, (28, 152, 214))
    box(plate, 101, 57, 118, 66, (39, 34, 28))
    box(plate, 103, 59, 114, 62, (231, 235, 237))
    for i in (95, 225):
        for j in (58, 120):
            screw(plate, i, j)
    # A high-contrast speckle target with a central fiducial.
    for _ in range(150):
        i, j = rng.integers([107, 63], [214, 118])
        disk(plate, int(i), int(j), rng.uniform(0.6, 2.8), (35, 29, 24))
    for r, c in [(24, 239), (20, 30), (14, 237), (8, 30), (3, 237)]:
        disk(plate, 160, 90, r, (c, c, c))
    for i in (113, 201):
        for j in (69, 111):
            box(plate, i-5, j-5, 10, 10, (26, 26, 26))
            box(plate, i-2, j-2, 4, 4, (244, 244, 244))

    for image in (background, plate):
        grain = rng.normal(0, 9, (h, w, 1))
        image[:] = np.clip(image * light[:, :, None] + grain, 0, 255)
        cv2.GaussianBlur(image, (9, 9), 1.8, dst=image)
    return background, plate


def render(case, path):
    """Sample the oversampled layers at distinct offsets, then encode H.264."""
    t, displacement, camera = motion(case)
    background, plate = rig(case.size, case.seed)
    rng = np.random.default_rng(case.seed + 1000)
    h, w = 180 * case.size, 320 * case.size
    y, x = np.indices((h, w), dtype=np.float32) * 4 + 1.5
    with av.open(str(path), "w") as output:
        stream = output.add_stream("libx264", rate=case.fps)
        codec = stream.codec_context
        codec.width, codec.height = w, h
        codec.pix_fmt = "yuv420p"
        codec.thread_count = 1
        codec.options = {"preset": "veryfast", "crf": "20", "bf": "0"}
        for time, offset, (cx, cy) in zip(t, displacement, camera):
            u = x - np.float32(4*cx)
            v = y - np.float32(4*cy)
            image = cv2.remap(background, u, v, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            pv = v - np.float32(4*offset)
            moving = cv2.remap(plate, u, pv, cv2.INTER_LINEAR)
            mask = (u >= 87*4*case.size) & (u <= 233*4*case.size)
            mask &= (pv >= 49*4*case.size) & (pv <= 131*4*case.size)
            image[mask] = moving[mask]
            if case.blur_px > 1:
                image = cv2.blur(image, (1, case.blur_px))
            gain = {"normal": 1, "dim": 0.36, "flicker": 0.73 + 0.22*np.sin(2*np.pi*4.3*time)}
            if case.lighting != "normal" or case.noise_sd:
                pixels = image.astype(np.float32) * gain[case.lighting]
                if case.noise_sd:
                    pixels += rng.normal(0, case.noise_sd, (h, w, 1))
                image = np.clip(pixels, 0, 255).astype(np.uint8)
            frame = av.VideoFrame.from_ndarray(image, format="bgr24")
            for packet in stream.encode(frame):
                output.mux(packet)
        for packet in stream.encode():
            output.mux(packet)


def generate_samples():
    samples = {
        "steady": Case(3.65, 2.4, fps=48, seconds=6, size=2),
        "shake": Case(7.2, 0.65, "flicker", 4, "shake", 41, 30, 6, 2),
    }
    manifest = {}
    for name, case in samples.items():
        render(case, SAMPLES / f"{name}.mp4")
        manifest[name] = {**asdict(case), "target": asdict(case.target),
                          "reference": asdict(case.reference), "synthetic": True}
    (SAMPLES / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    generate_samples()
