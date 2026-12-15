"""Correct shared contrast, one-sided illumination and missing detail on a common grid."""
import cv2
import numpy as np

from methods.core import (agrees, analysis_scale, byte, fit_plane, missing_support,
                          projected_columns, sample, variation_limit)


def repair_local(images, guides, reliable):
    """Apply the estimated corrections at input resolution, preserving untouched arrays."""
    h, w = images[0].shape[:2]
    scale = analysis_scale(images[0])
    size = round(w * scale), round(h * scale)
    if min(size) < 64:
        return images
    pair = list(images)
    if scale < 1:
        pair = [cv2.resize(a, size, interpolation=cv2.INTER_AREA) for a in images]
        guides = [cv2.resize(d, size) * (size[0] / w) for d in guides]
    tile = round(np.sqrt(min(size)) / 2)
    grid = tuple(round(n / tile) for n in size)

    x = [projected_columns(d, 2*i - 1) for i, d in enumerate(guides)]
    valid = [agrees(d, guides[1-i], x[i]) for i, d in enumerate(guides)]
    out = list(images)
    gain = None
    if all(reliable) and min(np.count_nonzero(m) for m in valid) >= 256:
        _balance(out, pair, x, valid, grid)
        reliable = [a is b for a, b in zip(images, out)]
        # Check clipping at input resolution, before area averaging hides it.
        if all(reliable) and all(map(_lifted_floor, pair)) and not all(map(_clipped_peak, images)):
            gain = _shared_gain(pair, x, valid, tile)
    fields = [_light_field(pair[i], pair[1-i], x[i], valid[i], grid) for i in range(2)]
    changes = [np.zeros_like(a, np.float32) for a in pair]
    # Both directions must attribute the excess to the same camera.
    if all(fields) and fields[0][0] != fields[1][0]:
        i = int(fields[1][0] > 0)
        changes[i] = cv2.resize(fields[i][1], size)
        pair[i] = byte(pair[i] - changes[i])

    for i, change in enumerate(changes):
        if reliable[i] and not reliable[1-i]:
            continue  # A corrected donor alone cannot justify changing its partner.
        _transfer(pair, guides[i], valid, i, grid, change)
        if gain is not None or change.any():
            result = out[i] - cv2.resize(change, (w, h))
            if gain is not None:
                result = 255 - (255 - result) * cv2.resize(gain[i], (w, h))[..., None]
            out[i] = byte(result)
    return tuple(out)


def _improves(before, after, reference, patches=1):
    """Require a typical reverse-match gain above residual variation and one code."""
    ref = np.float32(reference)
    residual = after - ref
    change = np.median(abs(before - ref) - abs(residual))
    return change > max(1, variation_limit(residual, 1) / np.sqrt(patches))


def _balance(images, pair, x, valid, grid):
    """Estimate a monotone camera response on matches and verify it in reverse."""
    # Use the camera with more luminance contrast as the reference.
    left, right = (cv2.cvtColor(p, cv2.COLOR_BGR2GRAY).std() for p in pair)
    if min(left, right) == 0:
        return  # A flat view has no response curve to estimate.
    i = int(left > right)
    j = 1 - i
    src = pair[i][valid[i]]
    dst = sample(pair[j], x[i])[valid[i]]
    curve = np.empty((256, 1, 3), np.uint8)
    for c in range(3):
        a, b = (np.bincount(p[:, c], minlength=256).cumsum() for p in (src, dst))
        levels = np.flatnonzero(np.diff(b, prepend=0))
        curve[:, 0, c] = byte(np.interp(a, b[levels], levels))

    # Require the typical reduction to exceed the variation left after correction.
    back = sample(pair[i], x[j])[valid[j]]
    if _improves(back, cv2.LUT(back[None], curve)[0], pair[j][valid[j]]):
        # Smooth the change in brightness so the original fine detail survives.
        def adjust(image):
            delta = np.float32(cv2.LUT(image, curve)) - image
            return byte(image + _blur(delta))

        images[i] = adjust(images[i])
        pair[i] = adjust(pair[i])
    else:
        _spatial_balance(images, pair, x, valid, grid)


def _spatial_balance(images, pair, x, valid, grid):
    """Fit smooth gain and offset where a relative loss of detail spans the view."""
    def smooth(a):
        return _blur(cv2.resize(a, grid, interpolation=cv2.INTER_AREA))

    def texture(image):
        gray = np.float32(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY))
        edges = cv2.resize(_gradient(_blur(gray)), grid, interpolation=cv2.INTER_AREA)
        # Normalize for brightness when choosing a camera, retain actual edges for gain.
        return _blur(edges), _blur(edges / np.sqrt(1 + smooth(gray)))

    strength, (a, b) = zip(*map(texture, pair))
    # A unit Gaussian on the grid averages about 4*pi independent cells.
    n = a.size / (4 * np.pi)
    difference = b.mean() - a.mean()
    if abs(difference) <= np.hypot(a.std(), b.std()) * np.sqrt(2 * np.log(n) / n):
        return

    i = int(difference < 0)
    j = 1 - i
    source, ref = pair[i], pair[j]
    # Estimate patch displacement from consistent matches. Fall back to the
    # view-wide displacement only where an entire neighborhood is unsupported.
    dx = x[i] - np.arange(source.shape[1], dtype=np.float32)
    support = smooth(np.float32(valid[i]))
    offset = smooth(np.where(valid[i], dx, 0))
    shift = np.divide(offset, support, where=support > 0,
                      out=np.full_like(offset, dx[valid[i]].mean()))
    pos = projected_columns(shift * (grid[0] / source.shape[1]), 1)
    # Regularize the edge ratio by the variance of uniform one-code rounding.
    s, t = strength[i], sample(strength[j], pos)
    gain = np.maximum(1, np.sqrt((t*t + 1/12) / (s*s + 1/12)))
    bias = sample(smooth(np.float32(ref)), pos) - smooth(np.float32(source)) * gain[..., None]

    def adjust(image):
        size = image.shape[1::-1]
        return byte(image * cv2.resize(gain, size)[..., None] + cv2.resize(bias, size))

    proposal = adjust(source)
    before = sample(source, x[j])[valid[j]]
    after = sample(proposal, x[j])[valid[j]]
    if _improves(before, after, ref[valid[j]], n):
        images[i] = proposal if images[i] is source else adjust(images[i])
        pair[i] = proposal


def _shared_gain(pair, x, valid, tile):
    """Remove only spatially varying light that explains a disagreement in both views."""
    kernel = np.ones((2 * tile + 1,) * 2, np.uint8)
    low = [cv2.erode(im.min(2), kernel) for im in pair]
    veil = [cv2.GaussianBlur(np.float32(v), (0, 0), tile) for v in low]
    black = min(v.min() for v in veil)
    gain = [(255 - black) / np.maximum(255 - v, 1) for v in veil]
    proposal = [byte(255 - (255 - a) * g[..., None]) for a, g in zip(pair, gain)]
    def error(images, i):
        other = sample(images[1-i], x[i])
        return cv2.absdiff(images[i], other)[valid[i]].mean(axis=1)

    for i in range(2):
        improvement = error(pair, i) - error(proposal, i)
        # Average over support so sub-code fluctuations cannot justify a global edit.
        if improvement.mean() <= variation_limit(improvement, 1) / np.sqrt(improvement.size):
            return None
    return gain


def _clipped_peak(image):
    histogram = np.bincount(image.max(axis=2).ravel(), minlength=256)
    # Compare an endpoint spike to the counting fluctuation in both bins.
    lo, hi = histogram[-2:]
    return hi - lo > np.sqrt(2 * (hi + lo) * np.log(histogram.sum()))


def _lifted_floor(image):
    """Require shadows lifted above the contrast, bright highlights and a color spread."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    contrast = gray.std()
    dark = image.min(2)
    floor = np.quantile(dark, 1 / np.sqrt(gray.size))
    headroom = 255 - np.percentile(gray, 99)
    return floor > headroom and 0 < contrast < min(floor, (image.max(2) - dark).mean())


def _blur(image):
    return cv2.GaussianBlur(image, (0, 0), 1)


def _light_field(target, donor, x, valid, grid):
    """Estimate smooth, signed excess light relative to the usual exposure offset."""
    difference = target.astype(np.float32) - sample(donor, x)
    # Average color and its validity mask on the same grid.
    difference[~valid] = 0
    cells = cv2.resize(np.dstack((difference, valid)), grid, interpolation=cv2.INTER_AREA)
    residual, support = cells[..., :3], cells[..., 3]
    known = support > 0
    if known.sum() < 4:
        return None
    residual[known] /= support[known, None]
    residual -= np.median(residual[known], axis=0)
    smooth = _blur(residual * support[..., None])
    field = smooth / np.maximum(_blur(support)[..., None], np.finfo(np.float32).eps)
    threshold = variation_limit(residual[known].mean(1), resolution=1)
    # Test equally populated tails relative to the median, in both directions.
    intensity = field.mean(2)
    signal = intensity[known]
    extent = np.sqrt(signal.size)
    q = 1 / extent
    low, middle, high = np.quantile(signal, [q, 0.5, 1 - q])
    skew = low + high - 2 * middle
    if abs(skew) <= threshold:
        return None
    sign = np.sign(skew)
    excess = sign * intensity
    bright = excess > threshold
    count, labels = cv2.connectedComponents(bright.astype(np.uint8))
    sizes = np.bincount(labels[known], minlength=count)
    keep = bright & (sizes[labels] >= extent)
    # A one-sided tail should be visible above the noise floor in every channel.
    peak = high if sign > 0 else -low
    light = sign * field[known & (excess >= peak)]
    if (not keep.any() or np.median(light, axis=0).min() <= threshold or
            peak < 2 * threshold or abs(skew) < 0.5 * peak or
            np.median(support[keep & known]) < 0.5 * np.median(support[known])):
        return None
    if sign < 0:
        return sign, None  # The other camera needs the correction.
    # The inferred excess cannot exceed the observed signal in dark pixels.
    size = target.shape[1::-1]
    footprint = cv2.resize(np.float32(keep), size) > 0.5
    negative = (cv2.resize(field, size) > target + threshold / 2).any(2)
    if (negative & footprint).sum() > np.sqrt(footprint.sum()):
        return None
    gain = np.clip(excess / threshold, 0, 1) * _blur(keep.astype(np.float32))
    return sign, np.maximum(field, 0) * gain[..., None]


def _gradient(low):
    return cv2.magnitude(cv2.Sobel(low, -1, 1, 0), cv2.Sobel(low, -1, 0, 1)) / 8


def _contrast(image, region=None):
    """Compare smoothed edges with fine detail in a moving window or a single region."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
    low = cv2.GaussianBlur(gray, (0, 0), 1.6)
    edge = _gradient(low)
    fine = abs(cv2.Laplacian(gray, -1))
    if region is None:
        edge, fine = cv2.blur(edge, (15, 15)), cv2.blur(fine, (15, 15))
    else:
        mask, interior = region
        edge, fine = edge[mask].mean(), fine[interior].mean()
    return edge, (1 + edge) / (1 + fine)


def _distributed(target, donor, x, valid, error):
    """Partially transfer a texture loss only when it recurs across the image."""
    h, w = error.shape
    broad, ratio = _contrast(target)
    reference, other = (sample(band, x) for band in _contrast(donor))
    local = cv2.blur(error, (15, 15))
    nearby = cv2.blur(np.float32(valid), (31, 31))
    weak = (broad > 2 * reference) & (ratio > np.maximum(0.5, 1.5 * other))
    weak &= (local > np.median(local)) & (nearby > 0.125) & (x >= 0) & (x <= w-1)
    grid = max(1, round(w / 72)), max(1, round(h / 72))
    fraction = cv2.resize(np.float32(weak), grid, interpolation=cv2.INTER_AREA)
    if (fraction > 1 / 64).sum() <= 2 * np.sqrt(fraction.size):
        return None
    # A lighting difference can alter contrast without destroying stereo matches.
    if not missing_support(valid[weak], nearby[weak]):
        return None
    region = cv2.dilate(np.float32(weak), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
    return 0.8 * cv2.GaussianBlur(region, (0, 0), 3)[..., None]


def _transfer(pair, d, support, i, grid, change):
    target, donor = pair[i], pair[1-i]
    valid, other = support[i], support[1-i]
    direction = 2*i - 1
    if valid.sum() < 64:
        return
    # Nearest verified disparity is a proposal. A full fill needs its own plane.
    _, labels = cv2.distanceTransformWithLabels(np.uint8(~valid), cv2.DIST_L2, 5,
                                                labelType=cv2.DIST_LABEL_PIXEL)
    x = projected_columns(d[valid][labels-1], direction)
    delta = target.astype(np.float32) - sample(donor, x)
    delta -= np.median(delta[valid], axis=0)
    error = cv2.blur(np.abs(delta).mean(2), (7, 7))
    cells = cv2.resize(error, grid, interpolation=cv2.INTER_AREA)
    threshold = np.median(cells) + variation_limit(cells, 1)
    discrepancy = np.abs(cv2.GaussianBlur(delta, (0, 0), 2)).mean(2)
    weight = _distributed(target, donor, x, valid, discrepancy)
    update = np.zeros_like(change) if weight is None else weight * delta

    h, w = d.shape
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    mask = cv2.morphologyEx(np.uint8(discrepancy > threshold), cv2.MORPH_CLOSE, kernel)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    for label, (x, y, width, height, area) in enumerate(stats[1:], 1):
        radius = np.sqrt(area / np.pi)
        if radius < 9 or 4 * area < width**2 + height**2:
            continue
        pad = round(radius * 1.6)
        rows = slice(max(0, y-pad), min(h, y+height+pad))
        cols = slice(max(0, x-pad), min(w, x+width+pad))
        roi = rows, cols
        mask = np.uint8(labels[roi] == label)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(mask, contours, -1, 1, -1)
        core = mask.astype(bool)
        dist = cv2.distanceTransform(1-mask, cv2.DIST_L2, 5)
        ring = (dist > 0.35 * radius) & (dist < 1.25 * radius)
        pos = fit_plane(d[roi], valid[roi], core, ring, direction)
        if pos is None:
            continue
        pos += cols.start
        if not ((pos >= 0) & (pos <= w-1))[core].all():
            continue
        # A valid match on the donor footprint may belong to a different surface.
        donor_ok = sample(np.uint8(other[rows]), np.float32(pos), cv2.INTER_NEAREST)
        if not missing_support(donor_ok[core], donor_ok[ring]):
            continue
        a = target[roi].astype(np.float32)
        b = sample(donor[rows], np.float32(pos), cv2.INTER_CUBIC).astype(np.float32)
        distance = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
        region = core, distance > distance.max() / 2
        if _contrast(a, region)[1] > 2 * _contrast(b, region)[1]:
            diff = a - b
            diff -= np.median(diff[ring], axis=0)
            update[roi] += (diff - update[roi]) * _blur(np.float32(core))[..., None]
    change += update
