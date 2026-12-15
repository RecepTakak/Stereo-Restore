"""Estimate sampling reliability without labels or externally supplied masks."""
import cv2
import numpy as np

from methods.core import analysis_scale, variation_limit
from methods.optics import match_bandwidth


def interpolate_clipped(image):
    """Switch only saturated samples to the mean of their unsaturated neighbors."""
    h, w = image.shape[:2]
    clipped = (image == 0) | (image == 255)
    count = np.count_nonzero(clipped)
    if count < np.sqrt(h * w) or count == image.size:
        return image
    outlier = cv2.absdiff(image, cv2.medianBlur(image, 3)) > 127
    hits = outlier & clipped
    if np.count_nonzero(hits) * 2 <= np.count_nonzero(outlier):
        return image
    # Reject localized highlights and isolated high-contrast edges.
    hot = hits.any(2)
    hot[[0, -1], :] = hot[:, [0, -1]] = False
    grid = max(1, w // 32), max(1, h // 32)
    fraction = cv2.resize(np.float32(hot), grid, interpolation=cv2.INTER_AREA)
    if np.median(fraction) == 0 or hot.sum() <= np.sqrt(h * w):
        return image
    # Infer whether clipping occurs per channel or across the entire pixel.
    mono = (image.min(2) == 255) | (image.max(2) == 0)
    if np.count_nonzero(mono & hot) > hot.sum() / 2:
        clipped = np.repeat(mono[..., None], 3, axis=2)
    good = np.float32(~clipped)
    support = cv2.blur(good, (3, 3))
    mean = cv2.blur(image * good, (3, 3)) / support.clip(1/9)
    fill = np.where(support >= 3/9, np.rint(mean), cv2.medianBlur(image, 5))
    return np.where(clipped, fill, image).astype(np.uint8)


def biased_axis(image, sigma):
    """Find an axis with a widespread excess of positive local extrema."""
    h, w = image.shape[:2]
    scale = analysis_scale(image)
    if min(h, w) * scale < 64:
        return None
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    z = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA).astype(np.float32)

    def excess(a, r):
        left, center, right = a[:, :-2*r], a[:, r:-r], a[:, 2*r:]
        positive = np.maximum(center - cv2.max(left, right), 0)
        negative = np.maximum(cv2.min(left, right) - center, 0)
        grid = a.shape[1] // 32, a.shape[0] // 32
        power = cv2.resize(positive**2 - negative**2, grid, interpolation=cv2.INTER_AREA)
        return np.percentile(power, (25, 50))

    # Require a positive lower quartile and twice the perpendicular RMS excess.
    for r in (1, 2):
        stats = np.array([excess(z, r), excess(z.T, r)])
        axis = int(stats[:, 1].argmax())
        floor = max(1, stats[1-axis, 1], (scale*sigma / 2)**2)
        if stats[axis, 0] > 0 and stats[axis, 1] > 4 * floor:
            return axis
    return None


def lower_envelope(image, axis):
    if axis is None:
        return image
    width = 2 * round(3 / analysis_scale(image)) + 1
    kernel = np.ones((1, width), np.uint8)
    return cv2.morphologyEx(image, cv2.MORPH_OPEN, kernel.T if axis else kernel)


def estimate_noise(image, *, threshold=None):
    """Return the quiet-tile noise estimate or zero below the detection limit."""
    h, w = image.shape[:2]
    if image.dtype != np.uint8 or image.shape[2:] != (3,) or min(h, w) < 2:
        raise ValueError("Expected an 8-bit BGR image at least 2x2 pixels")
    sy, sx = 2 * max(1, h // 512), 2 * max(1, w // 512)
    a = image[:h - h % 2, :w - w % 2]
    hh = (a[::sy, ::sx].astype(np.int16) - a[1::sy, ::sx]
          - a[::sy, 1::sx] + a[1::sy, 1::sx])
    hh = np.abs(hh - np.median(hh, axis=(0, 1)))
    rows, cols = hh.shape[0] // 16, hh.shape[1] // 16
    if rows and cols:
        tiles = hh[:16 * rows, :16 * cols].reshape(rows, 16, cols, 16, 3)
        levels = np.median(tiles, axis=(1, 3, 4))
    else:
        levels = np.median(hh)
    # Four independent samples double the deviation. Gaussian MAD is 0.67449σ.
    scale = 2 * 0.67449
    sigma = float(np.percentile(levels, 25) / scale)
    if threshold is not None:
        return sigma if sigma > threshold else 0
    if levels.size < 2:
        return sigma if sigma > np.sqrt(2 * np.log(hh.size)) else 0
    if sigma > variation_limit(levels / scale, 1):
        return sigma
    # Signal-dependent noise such as speckle grows with brightness, which spreads the tile levels
    # and raises the limit above. Repeat the test on noise relative to tile brightness.
    mean = a[::sy, ::sx][:16 * rows, :16 * cols].astype(np.float32).reshape(rows, 16, cols, 16, 3).mean(axis=(1, 3, 4))
    mean = np.maximum(mean, 1)
    relative = levels / scale / mean
    return sigma if np.percentile(relative, 25) > variation_limit(relative, 1 / float(np.median(mean))) else 0


def bilateral(image, sigma):
    return cv2.bilateralFilter(image, 9, 4 * sigma, min(2.5, 0.5 + sigma / 10)) if sigma else image


def independent_noise(pair, n, sigmas, widths=(0, 0), original=None):
    """Reject texture predictable from the other view at a common resolution."""
    h, w = pair[0].shape[:2]
    side = min(24, (w - n - 1) // 2, h // 2)
    if not any(sigmas) or side < 4 or n < 1:
        return sigmas
    observed = None
    if original is not None and any(a is not b for a, b in zip(pair, original)):
        observed = [cv2.erode(np.uint8(a == b), np.ones((2, 2), np.uint8), anchor=(0, 0))
                    for a, b in zip(pair, original)]
    pair, gains = zip(*map(match_bandwidth, pair, widths[::-1]))
    step = max(1, round(2 * max(map(abs, widths))))
    if step >= side:
        return 0, 0

    def detail(patch):
        a = patch.astype(np.float32)
        return (a[step:, step:] - a[step:, :-step] + a[:-step, :-step] - a[:-step, step:]) / 2

    estimates = []
    for y in np.linspace(0, h - side - 1, 4, dtype=int):
        for x in np.linspace(n, w - side - 1, 5, dtype=int):
            left = detail(pair[0][y:y+side+1, x:x+side+1])
            strip = detail(pair[1][y:y+side+1, x-n:x+side+1])
            start = cv2.matchTemplate(strip, left, cv2.TM_SQDIFF).argmin()
            right = strip[:, start:start+left.shape[1]]
            # Ignore interpolated samples when measuring independent noise power.
            if observed is not None:
                height, width = left.shape[:2]
                u = x - n + start
                keep = (observed[0][y:y+height, x:x+width] & observed[1][y:y+height, u:u+width]) > 0
                if not keep.any():
                    continue
                left, right = left[keep], right[keep]
            residual = left - right
            # Bound the noise by what remains after fitting a positive exposure gain.
            energy = np.array([np.mean(left**2), np.mean(right**2)])
            cross = max(0, np.mean(left * right))
            unexplained = energy - cross**2 / np.maximum(energy[::-1], np.finfo(np.float32).eps)
            estimates.append((np.mean(left * residual), -np.mean(right * residual),
                              np.median(np.abs(residual)) / 0.67449, *unexplained))
    if not estimates:
        return 0, 0
    p, q, scale, a, b = np.median(estimates, axis=0)
    # Use the robust total residual when only one camera has measurable
    # noise. With two candidates, covariance apportions it between them.
    power = np.minimum([p, q], scale**2) if all(sigmas) else (scale**2, scale**2)
    power = np.minimum(power, [a, b])
    # Subtract the extra one-code uncertainty when projecting a quantized
    # detail estimate back from a narrower bandwidth. Unit gain is unchanged.
    return tuple(max(0, s - (1 / float(g) - 1)) if v >= (s * g / 2)**2 else 0
                 for s, v, g in zip(sigmas, power, gains))
