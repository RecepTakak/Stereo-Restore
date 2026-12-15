"""Blind restoration of rectified 8-bit stereo pairs. No defect labels or training."""
import cv2
import numpy as np

from methods.artifacts import repair_local
from methods.core import agrees, byte, cost_volume, projected_columns, sample, select_disparity
from methods.optics import deblur, estimate_blur
from methods.sensor import (biased_axis, bilateral, estimate_noise, independent_noise,
                            interpolate_clipped, lower_envelope)


def auto_restore(left, right, calibration):
    """Return two BGR images for any downstream matcher. Never modify the inputs."""
    return stages((left, right), calibration)[-1]


def stages(pair, calibration):
    """Return the camera estimates, texture transfer and complete result for ablations."""
    if any(a.ndim != 3 or a.shape[2] != 3 or a.dtype != np.uint8 or len(a) < 2 for a in pair):
        raise ValueError("Expected two 8-bit BGR images at least 2x2 pixels")
    if pair[0].shape != pair[1].shape:
        raise ValueError("Rectified views must have the same dimensions")
    n = int(calibration["ndisp"])
    if not 0 < n < pair[0].shape[1]:
        raise ValueError("Use a disparity range in pixels of the input images")

    # All estimates are composable. Zero evidence gives the identity at each step.
    raw = tuple(map(interpolate_clipped, pair))
    widths = estimate_blur(raw)
    noise = independent_noise(raw, n, tuple(map(estimate_noise, raw)), widths, pair)
    axes = tuple(map(biased_axis, raw, noise))
    bounded = tuple(map(lower_envelope, raw, axes))
    spatial = tuple(deblur(a, k, 0.01 if all(widths) else 0.002) for a, k in zip(bounded, widths))
    base = tuple(map(bilateral, spatial, noise))
    # Use comparable signals for matching even when only one camera needs an edit.
    signals = tuple(a if axes[i] is not None else lower_envelope(a, axes[1-i])
                    for i, a in enumerate(spatial))
    levels = _levels(raw, bounded, noise)
    if not any(levels) and not any(widths) and all(np.all((a == 0) | (a == 255)) for a in raw):
        return base, base, base  # No unsaturated samples from which to infer a correction.
    guides = patch_guides(signals, calibration, levels)
    fine = restore_pair(base, guides, noise, soft=True, raw=raw, spatial=spatial, bounded=bounded)
    # A corrected camera alone cannot establish that its untouched partner is bad.
    reliable = tuple(x is y for x, y in zip(fine, pair))
    return base, fine, repair_local(fine, guides, reliable)


def _levels(raw, estimate, noise):
    return tuple(float(np.hypot(s, np.std(a.astype(np.float32) - b))) if a is not b else s
                 for a, b, s in zip(raw, estimate, noise))


def patch_guides(pair, calibration, sigmas, *, max_cells=2**27, max_tier=2, centering=1.0):
    """Estimate both disparity maps from a single patch cost volume."""
    h, w = pair[0].shape[:2]
    n = int(calibration["ndisp"])
    if not 0 < n < w:
        raise ValueError("Use a disparity range in pixels of the input images")
    if max_cells < 1:
        raise ValueError("The guide budget must be positive")
    # Bound memory for two float32 volumes to 1 GiB by default.
    factor = 1
    while h * w * n > max_cells * factor**3:
        factor *= 2
    size = round(w / factor), max(1, round(h / factor))
    scale = size[0] / w
    noise = min(sigmas) * scale
    tier = min(max_tier, int(noise / 10))
    window = (7 + 2 * tier,) * 2

    def signal(image):
        if factor > 1:
            image = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
        gray = cv2.transform(image.astype(np.float32), np.full((1, 3), 1 / 3, np.float32))
        return cv2.GaussianBlur(gray, (0, 0), (0.65, 0.8, 1.0)[tier])

    a, b = map(signal, pair)
    cost = cost_volume(a.shape, int(np.ceil(n * scale)))
    for d in range(cost.shape[2]):
        residual = a[:, d:] - b[:, :a.shape[1] - d]
        mse = cv2.blur(residual**2, window) - centering * cv2.blur(residual, window)**2
        cost[:, d:, d] = np.minimum(1, np.sqrt(np.maximum(mse, 0)) / 25)

    p1 = 0.12 + 0.006 * noise
    forward = select_disparity(cost, p1, 11 * p1)
    for d in range(cost.shape[2]):
        cost[:, d:, d] = cost[:, d:, d][:, ::-1]
    backward = select_disparity(cost, p1, 11 * p1)[:, ::-1]

    def consensus(d, other, direction):
        x = projected_columns(d, direction)
        estimate = np.where(agrees(d, other, x), (d + sample(other, x)) / 2, d)
        smooth = cv2.bilateralFilter(estimate, 15, 1.5, 5)
        return cv2.resize(smooth, (w, h)) / scale if factor > 1 else smooth

    return consensus(forward, backward, -1), consensus(backward, forward, 1)


def aligned_difference(pair, guides, i, interpolation=cv2.INTER_CUBIC):
    d = guides[i]
    x = projected_columns(d, 2 * i - 1)
    ok = agrees(d, guides[1 - i], x)
    diff = sample(pair[1 - i], x, interpolation).astype(np.float32) - pair[i]
    support = cv2.blur(ok.astype(np.float32), (13, 13))
    bias = cv2.blur(diff * ok[..., None], (13, 13)) / (support[..., None] + 0.1)
    return ok, diff, bias


def restore_pair(pair, guides, sigmas, *, soft=False, raw=None, spatial=None, bounded=None):
    """One donor weight from stereo agreement, local uncertainty and residual error.

    The strict default reproduces the original noise experiments. The plug-in
    enables photometric confidence for projections without a reliable return match.
    """
    levels = _levels(raw, spatial, sigmas) if raw is not None else sigmas
    output = list(pair)
    for i, level in enumerate(levels):
        if not level:
            continue
        sigma2 = sigmas[i]**2
        ok, delta, bias = aligned_difference(pair, guides, i)
        d = guides[i]
        x = projected_columns(d, 2*i - 1)
        trust = ok.astype(np.float32)
        if soft and sigma2:
            valid = np.isfinite(d) & (x >= 0) & (x <= d.shape[1] - 1)
            mismatch = cv2.blur(np.mean(delta**2, axis=2), (7, 7))
            trust = np.where(ok, 1, valid * sigma2 / (sigma2 + 4 * mismatch))

        delta -= bias
        error = cv2.blur(np.mean(delta**2, axis=2), (3, 3)).clip(0)
        variance = sigma2
        if raw is not None and spatial[i] is not raw[i]:
            correction = spatial[i].astype(np.float32) - raw[i]
            variance += 4 * cv2.blur(np.mean(correction**2, axis=2), (7, 7)).clip(0)
        trust *= variance / np.maximum(variance + error, 1e-6)
        cap = min(0.88, 1.1 * level / sum(levels))
        result = pair[i] + (cap * trust)[..., None] * delta

        # Restore only the clipped detail independently supported in both views.
        if raw is not None and bounded[i] is not raw[i]:
            shared = cv2.min(raw[i], sample(raw[1-i], x, cv2.INTER_CUBIC))
            removed = cv2.subtract(raw[i], bounded[i])
            result += trust[..., None] * np.minimum(removed, np.maximum(shared - result, 0))
        output[i] = byte(result)
    return tuple(output)
