"""Jiao et al. adaptation using stereo patch PCA and multiscale PCIE matching."""

from numpy.lib.stride_tricks import sliding_window_view
import cv2
import numpy as np

from baseline import disparity_pixels, make_matcher
from methods.core import cost_volume, select_disparity
from restore import agrees, projected_columns


def patch_pca(left, right):
    gray = [cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
            for image in (left, right)]
    samples = [sliding_window_view(image, (5, 5))[::5, ::5].reshape(-1, 25) for image in gray]
    _, basis = cv2.PCACompute(np.concatenate(samples), mean=None, maxComponents=4)
    return [np.stack([cv2.filter2D(image, -1, vector.reshape(5, 5)) for vector in basis], axis=2)
            for image in gray]


def stereo_denoise(noisy, features, opposite, disparity, opposite_disparity, direction):
    projected = projected_columns(disparity, direction)
    consistent = agrees(disparity, opposite_disparity, projected)
    height, width = consistent.shape
    rows = np.arange(height)[:, None]
    closest = np.rint(projected.clip(0, width - 1)).astype(np.int32)
    warped = opposite[rows, closest]
    radius = 6
    feature_pad, warped_pad, color_pad, mask_pad = [
        cv2.copyMakeBorder(image, radius, radius, radius, radius, cv2.BORDER_REFLECT_101)
        for image in (features, warped, noisy, consistent.astype(np.uint8))
    ]
    total = noisy.astype(np.float32)
    weights = np.ones((height, width), dtype=np.float32)
    for dy in range(-radius, radius + 1, 3):
        for dx in range(-radius, radius + 1, 3):
            if dy == dx == 0:
                continue
            y, x = radius + dy, radius + dx
            patch = np.s_[y:y + height, x:x + width]
            own = np.mean((features - feature_pad[patch])**2, axis=2)
            peer = np.mean((warped - warped_pad[patch])**2, axis=2)
            both = consistent & (mask_pad[patch] != 0)
            distance = np.where(both, 0.5 * (own + peer), own)
            weight = np.exp(-distance / 0.045**2)
            total += weight[..., None] * color_pad[patch]
            weights += weight
    return np.rint(total / weights[..., None]).astype(np.uint8)


def informative_edges(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gradient = cv2.Sobel(gray, -1, 1, 0, ksize=3, scale=1 / 8)
    return np.abs(cv2.boxFilter(gradient, -1, (5, 5), normalize=False)) / (
        cv2.boxFilter(np.abs(gradient), -1, (5, 5), normalize=False) + 0.5
    )


def pcie_match(left, right, disparities):
    a, b = patch_pca(left, right)
    edge_a, edge_b = informative_edges(left), informative_edges(right)
    coarse_a, coarse_b = cv2.pyrDown(a), cv2.pyrDown(b)
    height, width = edge_a.shape
    coarse_width = coarse_a.shape[1]
    cost = cost_volume((height, width), disparities)
    coarse_cost = []
    for d in range((disparities + 1) // 2):
        coarse_distance = np.abs(coarse_a[:, d:] - coarse_b[:, :coarse_width - d]).mean(axis=2)
        padded = cv2.copyMakeBorder(coarse_distance, 0, 0, d, 0, cv2.BORDER_REPLICATE)
        coarse_cost.append(cv2.resize(padded, (width, height), interpolation=cv2.INTER_LINEAR))
    for d in range(disparities):
        distance = np.abs(a[:, d:] - b[:, :width - d]).mean(axis=2)
        edge = np.abs(edge_a[:, d:] - edge_b[:, :width - d])
        combined = 0.65 * distance + 0.2 * edge + 0.15 * coarse_cost[d // 2][:, d:]
        cost[:, d:, d] = combined.clip(0, 1)
    return select_disparity(cost)


def match(left, right, calibration):
    # shortcut: shared patch PCA and a sparse search replace per-group local PCA.
    noisy_left, noisy_right = left, right
    matcher = make_matcher(calibration)
    disparity = disparity_pixels(matcher.compute(left, right))
    for _ in range(2):
        reverse = disparity_pixels(matcher.compute(cv2.flip(right, 1), cv2.flip(left, 1))[:, ::-1])
        a, b = patch_pca(left, right)
        left = stereo_denoise(noisy_left, a, b, disparity, reverse, -1)
        right = stereo_denoise(noisy_right, b, a, reverse, disparity, 1)
        disparity = pcie_match(left, right, int(calibration["ndisp"]))
    return disparity
