"""Synthetic camera damage for the tests (copied from the frozen weather_cases.py). Only the tests
see the damage labels and masks; the plug-in gets the damaged images alone."""
from zlib import crc32

import cv2
import numpy as np


def lens_flare_layer(shape, source_x, source_y=0.23):
    height, width = shape[:2]
    x = np.arange(width, dtype=np.float32)[None, :]
    y = np.arange(height, dtype=np.float32)[:, None]
    scale = min(height, width)

    def glow(cx, cy, radius):
        sigma = radius * scale
        distance = ((x - cx * width) / sigma)**2 + ((y - cy * height) / sigma)**2
        return np.exp(-0.5 * distance)

    warm = 1.8 * glow(source_x, source_y, 0.022) + 0.65 * glow(source_x, source_y, 0.11)
    ghost = 0.28 * glow(1 - source_x, 1 - source_y, 0.055)
    return (
        warm[..., None] * np.array([166, 220, 255], dtype=np.float32)
        + ghost[..., None] * np.array([225, 246, 126], dtype=np.float32)
    )


def streaks(image, density, rng, slope):
    """Slanted translucent streaks of varying lengths, widths and brightnesses."""
    h, w = image.shape[:2]
    layer = np.zeros((h, w), np.uint8)
    length = max(10, h // 24)
    for _ in range(round(h * w * density / length)):
        y = int(rng.integers(-length, h))
        x = int(rng.integers(-length, w + length))
        dy = round(length * rng.uniform(0.6, 1.5))
        dx = round(dy * (slope + rng.normal(0, 0.025)))
        cv2.line(layer, (x, y), (x + dx, y + dy), int(rng.integers(50, 180)),
                 max(1, round(dy / 32)), cv2.LINE_AA)
    alpha = cv2.GaussianBlur(layer, (0, 0), max(0.5, length / 55)).astype(np.float32) / 255
    wet = image + (np.float32([245, 238, 230]) - image) * alpha[..., None]
    return np.rint(wet).astype(np.uint8), alpha > 0.05


def droplets(image, count, rng, angle):
    """Approximate adherent droplets with refraction, soft focus and a bright rim."""
    h, w = image.shape[:2]
    wet = image.copy()
    affected = np.zeros((h, w), bool)
    for _ in range(count):
        radius = rng.uniform(0.028, 0.068) * min(h, w)
        cx, cy = map(float, rng.uniform(0.12, 0.88, 2) * (w, h))
        pad = int(np.ceil(2 * radius))
        y0, y1 = max(0, int(cy) - pad), min(int(cy) + pad, h)
        x0, x1 = max(0, int(cx) - pad), min(int(cx) + pad, w)
        y, x = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        dx, dy = (x - cx) / radius, (y - cy) / radius
        r = np.hypot(dx, dy * rng.uniform(0.74, 1.2)) * (1 + 0.08 * dy)
        depth = np.sqrt(np.maximum(1 - r**2, 0))
        factor = 1 - rng.uniform(1.2, 2.4) * depth
        src = cv2.remap(image, cx + factor * (x - cx), cy + factor * (y - cy),
                        cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        drop = cv2.GaussianBlur(src, (0, 0), radius * rng.uniform(0.07, 0.17)).astype(np.float32)
        rim = np.exp(-((r - 0.82) / 0.14)**2)
        light = rng.uniform(30, 90) * rim * (np.cos(angle) * dx + np.sin(angle) * dy)
        drop = 0.88 * drop + 17 + light[..., None]
        alpha = np.clip((1.07 - r) / 0.19, 0, 1)[..., None]
        roi = wet[y0:y1, x0:x1]
        roi[:] = np.rint(roi + alpha * (drop - roi)).clip(0, 255).astype(np.uint8)
        affected[y0:y1, x0:x1] |= r < 1
    return wet, affected


def damage(pair, scene, kind, strength, views, seed):
    """All strengths use working pixels. The two camera draws are independent."""
    damaged, masks = list(pair), [None, None]
    case = crc32(f"{scene}/{kind}/{strength}".encode())
    weather = np.random.default_rng([case, seed])
    slope = weather.uniform(-0.45, 0.45)
    angle = weather.uniform(0, 2 * np.pi)
    for i, image in enumerate(pair):
        if views not in ("both", ("left", "right")[i]):
            continue
        rng = np.random.default_rng([case, seed, i])
        h, w = image.shape[:2]
        if kind == "impulse":
            values = rng.random((h, w))
            out = image.copy()
            out[values < strength / 2] = 0
            out[values >= 1 - strength / 2] = 255
        elif kind == "gaussian":
            out = np.rint(image + rng.normal(0, strength, image.shape)).clip(0, 255).astype(np.uint8)
        elif kind == "blur":
            out = cv2.GaussianBlur(image, (0, 0), strength)
        elif kind == "defocus":
            z = np.arange(-strength, strength + 1)**2
            kernel = np.float32(z[:, None] + z <= strength**2)
            out = cv2.filter2D(image, -1, kernel / kernel.sum())
        elif kind == "rain":
            out, masks[i] = streaks(image, strength, rng, slope)
        elif kind == "droplets":
            out, masks[i] = droplets(image, strength, rng, angle)
        elif kind == "flare":
            light = lens_flare_layer(image.shape, rng.uniform(0.25, 0.8), rng.uniform(0.15, 0.65))
            out = cv2.addWeighted(image, 1, light, strength, 0, dtype=cv2.CV_8U)
            layer = cv2.normalize(light.mean(2), None, 0, 255, cv2.NORM_MINMAX, cv2.CV_8U)
            masks[i] = cv2.threshold(layer, 0, 1, cv2.THRESH_OTSU)[1].astype(bool)
        elif kind == "spot":
            mask = np.zeros((h, w), np.float32)
            center = (round(w * rng.uniform(0.3, 0.7)), round(h * rng.uniform(0.2, 0.8)))
            axes = (round(h * 0.04), round(h * 0.03))
            cv2.ellipse(mask, center, axes, rng.uniform(0, 180), 0, 360, 1, -1)
            mask = cv2.GaussianBlur(mask, (0, 0), min(axes) / 10)
            masks[i] = mask > 0.5
            out = np.rint(image * (1 - strength * mask[..., None])).astype(np.uint8)
        else:
            raise ValueError(kind)
        damaged[i] = out
    return tuple(damaged), masks


def mixtures(clean, scene, side, seed):
    """Fixed compound trials. Damage labels and masks stay on this side of the API."""
    other = "right" if side == "left" else "left"
    for a, strength, b, second, camera in (
        ("gaussian", 20, "impulse", 0.075, side),
        ("blur", 4, "gaussian", 30, other),
        ("rain", 0.12, "blur", 4, other),
        ("droplets", 8, "flare", 0.55, side),
        ("spot", 0.85, "flare", 0.55, other),
        ("rain", 0.12, "droplets", 8, side),
        ("defocus", 6, "impulse", 0.075, other),
    ):
        first, _ = damage(clean, scene, a, strength, side, seed)
        raw, _ = damage(first, scene, b, second, camera, seed + 1)
        views = side if camera == side else "both"
        yield (a + "+" + b, f"{strength}+{second}", views), raw
