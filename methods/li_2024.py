"""Li et al. (2024), doi:10.3934/era.2024195, §§2.1 and 2.3.

This adaptation uses the project's four-path SGM instead of the adaptive
cross pyramid. The refinement can also run on SGBM disparities alone.
"""

import cv2
import numpy as np

from methods.core import cost_volume, select_disparity
from restore import agrees, projected_columns


def refine(left_disp, right_disp):
    """Fill outliers with the smaller of two consistent neighbors (Eqs. 2.15–16)."""
    reliable = agrees(left_disp, right_disp, projected_columns(left_disp, -1))
    rows, cols = np.ogrid[:left_disp.shape[0], :left_disp.shape[1]]
    width = left_disp.shape[1]
    before = np.maximum.accumulate(np.where(reliable, cols, -1), axis=1)
    after = np.minimum.accumulate(np.where(reliable, cols, width)[:, ::-1], axis=1)[:, ::-1]
    # Without two anchors the paper's minimum is undefined. Keep the input there.
    filled = np.where((before >= 0) & (after < width),
                      np.minimum(left_disp[rows, before], left_disp[rows, after.clip(max=width - 1)]),
                      left_disp)
    # Section 2.3 specifies a median. Only smooth complete 3×3 neighborhoods.
    complete = cv2.erode(np.isfinite(filled).astype(np.uint8), np.ones((3, 3), np.uint8))
    return np.where(complete, cv2.medianBlur(filled, 3), filled)


def _features(image):
    """Encode a 5×5 window against its center and 3×3 mean (Fig. 3, Eq. 2.4)."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gradient = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=1, scale=0.5)
    center = gray.astype(np.uint16) * 9
    local = cv2.boxFilter(gray, cv2.CV_16U, (3, 3), normalize=False)
    low, high = np.minimum(center, local), np.maximum(center, local)
    padded = cv2.copyMakeBorder(center, 2, 2, 2, 2, cv2.BORDER_REFLECT_101)
    height, width = gray.shape
    code = np.zeros_like(gray, dtype=np.uint64)
    middle = np.where(center < local, 1, 2).astype(np.uint64)
    for y in range(5):
        for x in range(5):
            value = padded[y:y + height, x:x + width]
            mode = np.where(value <= low, 0, np.where(value >= high, 3, middle))
            code = (code << 2) | mode
    return code, gradient


def match(left, right, calibration):
    """Fuse iFCT, truncated color and horizontal gradient before SGM."""
    left_code, left_grad = _features(left)
    right_code, right_grad = _features(right)
    cost = cost_volume(left.shape[:2], int(calibration["ndisp"]))
    reverse = np.full_like(cost, 2)
    for d in range(cost.shape[2]):
        a, b = np.s_[:, d:], np.s_[:, :left.shape[1] - d]
        hamming = np.bitwise_count(left_code[a] ^ right_code[b]).astype(np.float32)
        color = cv2.absdiff(left[a], right[b]).mean(axis=2, dtype=np.float32)
        gradient = cv2.absdiff(left_grad[a], right_grad[b])
        fused = 0.9 * np.minimum(color, 7) + 0.1 * np.minimum(gradient, 2)
        # Use negative exponents so cost increases with disagreement (Eq. 2.6).
        score = 2 - np.exp(-hamming / 25) - np.exp(-fused / 700)
        cost[:, d:, d] = score
        reverse[:, d:, d] = score[:, ::-1]
    return refine(select_disparity(cost), select_disparity(reverse)[:, ::-1])
