"""Heo et al. adaptation with candidate-dependent non-local stereo costs."""

import cv2
import numpy as np

from methods.core import cost_volume, select_disparity


def support(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
    height, width = gray.shape
    radius = 6
    padded = cv2.copyMakeBorder(gray, radius, radius, radius, radius, cv2.BORDER_REFLECT_101)
    offsets = [(0, 0), (-3, 0), (3, 0), (0, -3), (0, 3), (-6, 0), (6, 0),
               (0, -6), (0, 6), (-3, -3), (-3, 3), (3, -3), (3, 3)]
    values = np.stack([padded[radius + y:radius + y + height,
                              radius + x:radius + x + width] for y, x in offsets], axis=2)
    patch_error = cv2.blur((gray[..., None] - values)**2, (3, 3))
    weights = np.exp(-patch_error / 18**2)
    weights /= weights.sum(axis=2, keepdims=True)
    return values, weights


def match(left, right, calibration):
    left_values, left_weights = support(left)
    right_values, right_weights = support(right)
    width = left.shape[1]
    cost = cost_volume(left.shape[:2], int(calibration["ndisp"]))
    for disparity in range(cost.shape[2]):
        left_slice = slice(disparity, None)
        right_slice = slice(None, width - disparity)
        weight_delta = left_weights[:, left_slice] - right_weights[:, right_slice]
        values = left_values[:, left_slice] + right_values[:, right_slice]
        intensity = 0.5 * np.abs(np.sum(weight_delta * values, axis=2))
        layout = 0.5 * np.abs(weight_delta).sum(axis=2)
        # shortcut: support distributions use total variation on a shared offset grid.
        data = intensity / 6 + 2 * layout
        cost[:, left_slice, disparity] = -np.log(0.99 * np.exp(-data) + 0.01) / np.log(100)
    return select_disparity(cost)
