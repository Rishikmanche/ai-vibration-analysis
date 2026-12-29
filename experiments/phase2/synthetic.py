"""Deterministic synthetic exposures of a vibrating planar target and its background."""
from dataclasses import dataclass
from functools import lru_cache

import av
import cv2
import numpy as np

from backend.vision import Region

WIDTH, HEIGHT, S = 256, 160, 4
CAMERAS = ("still", "translation", "rotation", "perspective")
SPLITS = {
    "dev": (11021, 12, 3, (2.2, 6.3, 9.9), 30),
    "calibration": (22031, 30, 6, (1.7, 5.4, 11.1), 36),
    "final": (33037, 48, 8, (2.6, 7.4, 12.7), 40),
}


@dataclass(frozen=True)
class Case:
    block: str
    texture_seed: int
    frequency_hz: float
    amplitude_px: float
    fps: int
    texture: str
    geometry: str
    background: str
    gain: float
    noise_sd: float
    crf: int
    shutter: float
    camera: str
    seconds: int = 3

    @property
    def center(self):
        return {"plate": (123, 79), "disk": (108, 91), "strip": (146, 70)}[self.geometry]

    @property
    def target(self):
        x, y = self.center
        return Region(x-20, y-14, 40, 28)

    @property
    def reference(self):
        return Region(196, 62, 52, 38)

    @property
    def truth_peak_exposed(self):
        return self.amplitude_px * float(np.sinc(self.frequency_hz * self.shutter / self.fps))

    @property
    def decoy_regions(self):
        if self.background == "decoy":
            return (Region(0, 0, 192, 49), Region(0, 51, 56, 109), Region(0, 114, 180, 46))
        return ()


def cases(split):
    """Balanced marginal factors, with all four camera trajectories paired by block."""
    seed, active, controls, frequencies, fps = SPLITS[split]
    rng = np.random.default_rng(seed)
    levels = (frequencies, (0.08, 0.35, 1.4), ("speckle", "stripes", "weak"),
              ("plate", "disk", "strip"), ("clean", "decoy", "poor"),
              (1., 0.45), (0., 9.), (15, 33), (0.12, 0.85))
    for count, static in ((active, False), (controls, True)):
        factors = [rng.permutation(np.resize(level, count)) for level in levels]
        for i, (f, a, texture, geometry, scene, gain, noise, crf, shutter) in enumerate(zip(*factors)):
            block = f"{split}-{i + (active if static else 0):03d}"
            texture_seed = seed * 100 + i + (active if static else 0)
            for camera in CAMERAS:
                yield Case(block, texture_seed, 0. if static else float(f), 0. if static else float(a), fps,
                           str(texture), str(geometry), str(scene), float(gain), float(noise),
                           int(crf), float(shutter), camera)


def vibration(case, time):
    phase = np.random.default_rng(case.texture_seed).uniform(-np.pi, np.pi)
    return case.amplitude_px * np.sin(2*np.pi*case.frequency_hz*time + phase)


def camera_matrix(camera, time):
    """Map the world plane to output pixels about the camera's optical center."""
    tau = 2*np.pi*time
    if camera == "still":
        return np.eye(3)
    if camera == "translation":
        return np.array([[1., 0., 1.3*np.sin(1.1*tau)],
                         [0., 1., 1.8*np.sin(2.15*tau + 0.4)], [0., 0., 1.]])
    if camera == "rotation":
        angle = 0.024*np.sin(1.85*tau)
        c, s = np.cos(angle), np.sin(angle)
        transform = np.array([[c, -s, 0.], [s, c, 0.], [0., 0., 1.]])
    elif camera == "perspective":
        transform = np.array([[1., 0.018*np.sin(1.25*tau), 0.5*np.sin(tau)],
                              [0., 1., 1.25*np.sin(2.05*tau)],
                              [0.00036*np.sin(1.4*tau), 0.00028*np.sin(2.05*tau), 1.]])
    else:
        raise ValueError(camera)
    center = np.array([[1., 0., 70.], [0., 1., 74.], [0., 0., 1.]])
    return center @ transform @ np.linalg.inv(center)


def coordinates(inverse, x, y):
    scale = inverse[2, 0]*x + inverse[2, 1]*y + inverse[2, 2]
    u = (inverse[0, 0]*x + inverse[0, 1]*y + inverse[0, 2]) / scale
    v = (inverse[1, 0]*x + inverse[1, 1]*y + inverse[1, 2]) / scale
    return u, v


@lru_cache(maxsize=4)
def scene(seed, texture, geometry, background_type, center):
    rng = np.random.default_rng(seed)
    h, w = HEIGHT*S, WIDTH*S
    y, x = np.indices((h, w), dtype=np.float32) / S

    def grain(step):
        small = rng.normal(0, 1, (HEIGHT//step + 1, WIDTH//step + 1)).astype(np.float32)
        return cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)

    common = 100 + 22 * grain(4) + 12 * grain(18)
    ref = (x > 191) & (x < 254) & (y > 56) & (y < 105)
    decoy = 120 + 34 * grain(4) + 24 * grain(12)
    if background_type == "poor":
        common = np.where(ref, common, 94 + 1.5 * grain(28))
    elif background_type == "decoy":
        common = np.where(ref, common, 96 + 9 * grain(14))
    x0, y0 = center
    if texture == "speckle":
        target = 145 + 51*grain(3) + 22*grain(10)
    elif texture == "stripes":
        target = 137 + 43*np.sin(0.9*x + 0.29*y) + 16*grain(9)
    else:
        target = 138 + 8*grain(6) + 7*grain(14)
    if geometry == "disk":
        alpha = ((x-x0)**2 + (y-y0)**2 <= 33**2)
    else:
        half_width, half_height = (38, 21) if geometry == "strip" else (34, 29)
        alpha = (np.abs(x-x0) <= half_width) & (np.abs(y-y0) <= half_height)

    def soften(image):
        return cv2.GaussianBlur(np.clip(image, 0, 255).astype(np.float32), (7, 7), 1.6)

    return soften(common), soften(decoy), soften(target), alpha.astype(np.uint8)


def render(case, path):
    """Integrate radiance at five midpoint times across each global-shutter exposure."""
    bg, decoy, plate, alpha = scene(case.texture_seed, case.texture, case.geometry, case.background, case.center)
    rng = np.random.default_rng(case.texture_seed + 51001)
    y, x = np.indices((HEIGHT, WIDTH), dtype=np.float32)
    x += 0.5
    y += 0.5
    offsets = (np.arange(5) / 5 - 0.4) * case.shutter / case.fps
    times = np.arange(case.seconds * case.fps) / case.fps
    vibrations = vibration(case, times[:, None] + offsets)
    with av.open(str(path), "w") as output:
        stream = output.add_stream("libx264", rate=case.fps)
        codec = stream.codec_context
        codec.width, codec.height = WIDTH, HEIGHT
        codec.pix_fmt = "yuv420p"
        codec.thread_count = 1
        codec.options = {"preset": "veryfast", "crf": str(case.crf), "bf": "0"}
        for ti, time in enumerate(times):
            image = np.zeros((HEIGHT, WIDTH), np.float32)
            for sub, offset in enumerate(offsets):
                instant = time + offset
                u, v = coordinates(np.linalg.inv(camera_matrix(case.camera, instant)).astype(np.float32), x, y)
                up, vp = u*S, v*S
                pixels = cv2.remap(bg, up, vp, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
                if case.decoy_regions:
                    shift = 1.0*np.sin(2*np.pi*3.3*instant + 0.3)
                    for box in case.decoy_regions:
                        selected = ((u >= box.x) & (u < box.x+box.width)
                                    & (v-shift >= box.y) & (v-shift < box.y+box.height))
                        mask = cv2.remap(decoy, up, vp-np.float32(S*shift), cv2.INTER_LINEAR,
                                         borderMode=cv2.BORDER_REFLECT)
                        pixels[selected] = mask[selected]
                moving = vp - np.float32(S*vibrations[ti, sub])
                mask = cv2.remap(alpha, up, moving, cv2.INTER_NEAREST) > 0
                patch = cv2.remap(plate, up, moving, cv2.INTER_LINEAR)
                pixels[mask] = patch[mask]
                image += pixels * np.float32(case.gain / len(offsets))
            if case.noise_sd:
                image += rng.normal(0, case.noise_sd, image.shape).astype(np.float32)
            frame = av.VideoFrame.from_ndarray(np.clip(image, 0, 255).astype(np.uint8), format="gray")
            for packet in stream.encode(frame):
                output.mux(packet)
        for packet in stream.encode():
            output.mux(packet)
