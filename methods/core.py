"""Shared stereo geometry, image sampling and four-path cost aggregation."""

import cv2
import numpy as np


def byte(values):
    return np.rint(values).clip(0, 255).astype(np.uint8)


def analysis_scale(image):
    h, w = image.shape[:2]
    return min(1, 512 / h, 768 / w)


def variation_limit(values, resolution=0):
    """Robust universal threshold, with a floor for quantized measurements."""
    mad = np.median(np.abs(values - np.median(values)))
    return max(resolution, mad / 0.67449) * np.sqrt(2 * np.log(values.size))


def disparity_pixels(fixed_point):
    disparity = fixed_point.astype(np.float32) / 16
    disparity[fixed_point < 0] = np.nan
    return disparity


def rematch(pair, matcher, forward=None):
    left, right = pair
    if forward is None:
        forward = disparity_pixels(matcher.compute(left, right))
    reverse = matcher.compute(right[:, ::-1], left[:, ::-1])[:, ::-1]
    return forward, disparity_pixels(reverse)


def sample(image, x, interpolation=cv2.INTER_LINEAR):
    y = np.broadcast_to(np.arange(len(image), dtype=np.float32)[:, None], x.shape)
    return cv2.remap(image, x, y, interpolation, borderMode=cv2.BORDER_REPLICATE)


def projected_columns(disparity, direction):
    columns = np.arange(disparity.shape[1], dtype=np.float32)
    return columns + direction * np.where(np.isfinite(disparity), disparity, 0)


def agrees(disparity, opposite, projected):
    rows = np.arange(disparity.shape[0])[:, None]
    last_column = disparity.shape[1] - 1
    nearest = np.rint(projected.clip(0, last_column)).astype(np.int32)
    consistent = np.abs(disparity - opposite[rows, nearest]) <= 1.0
    return (projected >= 0) & (projected <= last_column) & consistent


def missing_support(inside, around):
    """A candidate must lose at least half the match support of its surroundings."""
    return bool(inside.size and around.size and 2 * inside.mean() < around.mean())


def fit_plane(disparity, valid, core, ring, direction):
    """Project through a hole only when the surround supports one disparity plane."""
    support = ring & valid
    if not missing_support(valid[core], valid[ring]):
        return None
    y, x = np.nonzero(support)
    if x.size < 3:
        return None
    points = np.column_stack((x, y)).astype(np.float32)
    targets = points.copy()
    targets[:, 0] += direction * disparity[y, x]
    plane = cv2.estimateAffine2D(points, targets, ransacReprojThreshold=1)[0]
    if plane is None or not np.isfinite(plane).all():
        return None
    yy, xx = np.indices(core.shape)
    pos = plane[0, 0]*xx + plane[0, 1]*yy + plane[0, 2]
    depth = (pos - xx) * direction
    inlier = support & (np.abs(depth - disparity) < 1)
    # A strip of matches along one side can be a true depth discontinuity.
    angle = np.arctan2(yy - yy[core].mean(), xx - xx[core].mean())
    sectors = np.floor(angle * 4 / np.pi).astype(int) % 8
    counts = np.bincount(sectors[inlier], minlength=8)
    if np.any(counts <= np.sqrt(np.bincount(sectors[ring], minlength=8))):
        return None
    return pos if (depth[core] >= 0).all() else None


def cost_volume(shape, disparities):
    return np.full((*shape, disparities), 2, dtype=np.float32)


def select_disparity(cost, p1=0.045, p2=0.28):
    """Aggregate a normalized cost volume along four SGM paths."""
    total = np.zeros_like(cost)
    for axis in (0, 1):
        oriented_cost = np.moveaxis(cost, axis, 1)
        oriented_total = np.moveaxis(total, axis, 1)
        for direction in (1, -1):
            line = oriented_cost[:, ::direction]
            accumulated = oriented_total[:, ::direction]
            previous = line[:, 0]
            accumulated[:, 0] += previous
            for position in range(1, line.shape[1]):
                minimum = previous.min(axis=1, keepdims=True)
                transition = np.minimum(previous, minimum + p2)
                transition[:, 1:] = np.minimum(transition[:, 1:], previous[:, :-1] + p1)
                transition[:, :-1] = np.minimum(transition[:, :-1], previous[:, 1:] + p1)
                previous = line[:, position] + transition - minimum
                accumulated[:, position] += previous

    winner = total.argmin(axis=2)
    last = total.shape[2] - 1
    rows, cols = np.ogrid[:winner.shape[0], :winner.shape[1]]
    left_cost = total[rows, cols, np.maximum(winner - 1, 0)]
    right_cost = total[rows, cols, np.minimum(winner + 1, last)]
    center_cost = total[rows, cols, winner]
    curvature = left_cost + right_cost - 2 * center_cost
    interior = (winner > 0) & (winner < last) & (winner < cols) & (curvature > 1e-6)
    offset = np.divide(0.5 * (left_cost - right_cost), curvature,
                       out=np.zeros_like(curvature), where=interior)
    return np.where(winner <= cols, winner + offset.clip(-0.5, 0.5), np.nan).astype(np.float32)
