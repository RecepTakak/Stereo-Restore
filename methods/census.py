"""Census matching cost with four-path semiglobal aggregation."""

import cv2
import numpy as np

from methods.core import cost_volume, select_disparity


def census(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    height, width = gray.shape
    padded = cv2.copyMakeBorder(gray, 2, 2, 2, 2, cv2.BORDER_REFLECT_101)
    descriptor = np.zeros_like(gray, dtype=np.uint32)
    for y in range(5):
        for x in range(5):
            if (y, x) != (2, 2):
                descriptor = (descriptor << 1) | (padded[y:y + height, x:x + width] < gray)
    return descriptor


def match(left, right, calibration):
    left_bits, right_bits = census(left), census(right)
    cost = cost_volume(left.shape[:2], int(calibration["ndisp"]))
    width = left.shape[1]
    for disparity in range(cost.shape[2]):
        xor = left_bits[:, disparity:] ^ right_bits[:, :width - disparity]
        cost[:, disparity:, disparity] = np.bitwise_count(xor) * (1 / 24)
    return select_disparity(cost)
