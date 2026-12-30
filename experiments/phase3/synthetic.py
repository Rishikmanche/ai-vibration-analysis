"""Held-out geometry stress clips derived from the Phase 2 fixture renderer."""

from dataclasses import dataclass

import av
import cv2
import numpy as np

from backend.vision import Region
from experiments.phase2.synthetic import HEIGHT, S, WIDTH, coordinates, scene
from experiments.phase2.synthetic import Case as Fixture

CAMERAS = ("still", "translation", "rotation", "perspective", "parallax")
# A block reuses the scene and underlying vibration across camera conditions.
SPLITS = {
    "development": (40921, 6, 3, (2.2, 4.4, 8.0)),
    "calibration": (51767, 12, 24, (2.7, 5.6, 9.0)),
    "final": (63197, 27, 12, (3.1, 6.8, 10.2)),
}


@dataclass(frozen=True)
class Case(Fixture):
    @property
    def static_plane(self):
        # Reuse high-contrast stationary texture. The decoys have their own texture.
        return self.background if self.background in ("clean", "poor") else "clean"

    @property
    def decoy_regions(self):
        if self.background == "minority":
            return (Region(1, 10, 45, 130),)
        if self.background == "majority":
            # A larger coherent layer leaves some stationary texture and the manual ROI.
            return (Region(1, 8, 189, 42), Region(1, 50, 62, 102), Region(63, 118, 129, 34))
        return ()


def cases(split):
    seed, moving, stationary, frequencies = SPLITS[split]
    rng = np.random.default_rng(seed)
    # Active factor levels are permuted separately. Null nuisance factors are
    # sampled independently from the same law in each split.
    levels = ((0.08, 0.35, 1.4), frequencies, ("speckle", "stripes", "weak"),
              ("plate", "disk", "strip"), ("clean", "minority", "majority", "poor"),
              (0., 4.), (15, 27), (0.18, 0.72))
    active = list(zip(*(rng.permutation(np.resize(v, moving)) for v in levels)))
    controls = [tuple(rng.choice(v).item() for v in levels) for _ in range(stationary)]
    for i, (a, f, texture, shape, background, noise, crf, shutter) in enumerate(active + controls):
        if i >= moving:
            a = f = 0.
        for camera in CAMERAS:
            yield Case(
                f"{split}-{i:03d}", seed * 100 + i, float(f), float(a), 32,
                str(texture), str(shape), str(background), 1., float(noise), int(crf),
                float(shutter), camera,
            )


def camera_matrix(camera, time):
    """Project the reference plane about an off-centre camera pivot."""
    time = 2*np.pi*time
    if camera == "still":
        return np.eye(3)
    if camera == "translation":
        return np.array([[1., 0., 1.0*np.sin(1.57*time)],
                         [0., 1., 1.7*np.sin(2.04*time)], [0., 0., 1.]])
    if camera == "rotation":
        angle = .027*np.sin(1.61*time)
        c, s = np.cos(angle), np.sin(angle)
        matrix = np.array([[c, -s, 0.], [s, c, 0.], [0., 0., 1.]])
    else:
        matrix = np.array([[1., .014*np.sin(1.05*time), .7*np.sin(.92*time)],
                           [0., 1., 1.05*np.sin(1.93*time)],
                           [.00036*np.sin(1.48*time), .00032*np.sin(1.93*time), 1.]])
    center = np.array([[1., 0., 70.], [0., 1., 74.], [0., 0., 1.]])
    return center @ matrix @ np.linalg.inv(center)


def render(case, path):
    """Average three radiance samples within a global shutter exposure."""
    background, decoy, plate, alpha = scene(
        case.texture_seed, case.texture, case.geometry, case.static_plane, case.center)
    rng = np.random.default_rng(case.texture_seed + 80809)
    phase = np.random.default_rng(case.texture_seed).uniform(-np.pi, np.pi)
    y, x = np.indices((HEIGHT, WIDTH), dtype=np.float32) + 0.5
    offsets = (np.arange(3) - 1)/3 * case.shutter/case.fps
    times = np.arange(case.seconds * case.fps)/case.fps
    decoys = case.decoy_regions
    with av.open(str(path), "w") as output:
        stream = output.add_stream("libx264", rate=case.fps)
        codec = stream.codec_context
        codec.width, codec.height = WIDTH, HEIGHT
        codec.pix_fmt = "yuv420p"
        codec.thread_count = 1
        codec.options = {"preset": "veryfast", "crf": str(case.crf), "bf": "0"}
        for time in times:
            image = np.zeros((HEIGHT, WIDTH), np.float32)
            for instant in time + offsets:
                inverse = np.linalg.inv(camera_matrix(case.camera, instant)).astype(np.float32)
                u, v = coordinates(inverse, x, y)
                us, vs = u*S, v*S
                # The upper and left background is on a second depth plane in
                # the parallax condition. Its apparent baseline differs.
                bg_y = vs
                if case.camera == "parallax":
                    delta = 1.4*np.sin(2*np.pi*1.93*instant)
                    far = (u < 82) | (v < 54)
                    bg_y = vs - np.float32(S*delta)*far
                pixels = cv2.remap(background, us, bg_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
                if decoys:
                    delta = 1.5*np.sin(2*np.pi*3.35*instant + .3)
                    decoy_y = v - np.float32(delta)
                    selected = np.zeros_like(pixels, dtype=bool)
                    for box in decoys:
                        selected |= ((u >= box.x) & (u < box.x+box.width)
                                     & (decoy_y >= box.y) & (decoy_y < box.y+box.height))
                    patch = cv2.remap(decoy, us, decoy_y*S, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
                    pixels[selected] = patch[selected]
                offset = case.amplitude_px*np.sin(2*np.pi*case.frequency_hz*instant + phase)
                target_y = vs - np.float32(S*offset)
                target_mask = cv2.remap(alpha, us, target_y, cv2.INTER_NEAREST) > 0
                patch = cv2.remap(plate, us, target_y, cv2.INTER_LINEAR)
                pixels[target_mask] = patch[target_mask]
                image += pixels/len(offsets)
            if case.noise_sd:
                image += rng.normal(0, case.noise_sd, image.shape).astype(np.float32)
            frame = av.VideoFrame.from_ndarray(np.clip(image, 0, 255).astype(np.uint8), format="gray")
            for packet in stream.encode(frame):
                output.mux(packet)
        for packet in stream.encode():
            output.mux(packet)
