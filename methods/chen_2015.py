"""Chen et al. adaptation with iterative relative-blur estimation."""

import cv2
import numpy as np

from baseline import disparity_pixels, make_matcher
from methods.core import cost_volume, select_disparity
from restore import agrees, projected_columns

SIGMAS = np.array([0, 0.5, 0.75, 1, 1.5, 2.25], dtype=np.float32)
BLUR_LEVELS = np.r_[-SIGMAS[:0:-1]**2, SIGMAS**2]


def blur_stack(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
    return [gray, *(cv2.GaussianBlur(gray, (0, 0), float(sigma)) for sigma in SIGMAS[1:])]


def relative_blur(left, right, disparity, opposite, count):
    projected = projected_columns(disparity, -1)
    good = agrees(disparity, opposite, projected)
    y, x = np.nonzero(good)
    xr = np.rint(projected[y, x]).astype(np.int32)
    texture = np.maximum(np.abs(left[0][y, x] - left[3][y, x]),
                         np.abs(right[0][y, xr] - right[3][y, xr]))
    y, x, xr = (values[texture > 0.02] for values in (y, x, xr))
    labels = np.rint(disparity[y, x]).astype(np.int32).clip(0, count - 1)
    support = np.bincount(labels, minlength=count)
    usable = support >= 24
    if not usable.any():
        return np.zeros(count, dtype=np.float32)
    weights = []
    for level in BLUR_LEVELS:
        index = np.argmin(np.abs(SIGMAS**2 - abs(level)))
        a = left[index if level > 0 else 0][y, x]
        b = right[index if level < 0 else 0][y, xr]
        weights.append(np.bincount(labels, weights=np.minimum((a - b)**2, 0.03), minlength=count))
    estimated = BLUR_LEVELS[np.argmin(weights, axis=0)]
    indices = np.flatnonzero(usable)
    if len(indices) == 1:
        return np.full(count, estimated[indices[0]], dtype=np.float32)
    fit = np.polynomial.Polynomial.fit(
        indices, estimated[usable], deg=min(2, len(indices) - 1), w=np.sqrt(support[usable]),
    )
    return fit(np.arange(count).clip(indices[0], indices[-1])).clip(BLUR_LEVELS[0], BLUR_LEVELS[-1])


def blur_match(left, right, curve):
    gx_left = [cv2.Sobel(img, -1, 1, 0, ksize=3, scale=1 / 8) for img in left]
    gx_right = [cv2.Sobel(img, -1, 1, 0, ksize=3, scale=1 / 8) for img in right]
    shape = left[0].shape
    cost = cost_volume(shape, len(curve))
    for d, level in enumerate(curve):
        index = np.argmin(np.abs(SIGMAS**2 - abs(level)))
        a, b = (index, 0) if level >= 0 else (0, index)
        cut = shape[1] - d
        intensity = np.abs(left[a][:, d:] - right[b][:, :cut]).clip(0, 0.15)
        gradient = np.abs(gx_left[a][:, d:] - gx_right[b][:, :cut]).clip(0, 0.1)
        cost[:, d:, d] = cv2.blur(0.65 * intensity + 0.35 * gradient, (3, 3))
    # shortcut: four-path SGM replaces non-local minimum-spanning-tree aggregation.
    return select_disparity(cost, p1=0.012, p2=0.08)


def match(left, right, calibration):
    count = int(calibration["ndisp"])
    matcher = make_matcher(calibration)
    disparity = disparity_pixels(matcher.compute(left, right))
    reverse = disparity_pixels(matcher.compute(cv2.flip(right, 1), cv2.flip(left, 1))[:, ::-1])
    stack_left, stack_right = blur_stack(left), blur_stack(right)
    for iteration in range(2):
        curve = relative_blur(stack_left, stack_right, disparity, reverse, count)
        disparity = blur_match(stack_left, stack_right, curve)
        if iteration == 0:
            reverse = blur_match([img[:, ::-1] for img in stack_right],
                                 [img[:, ::-1] for img in stack_left], -curve)[:, ::-1]
    return disparity
