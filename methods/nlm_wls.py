"""NLM, SGBM and WLS in the order used by Li et al. (2023), Sensors 23, 7372."""

import cv2

from baseline import disparity_pixels, make_matcher


def denoise(image, sigma):
    if not sigma:
        return image
    return cv2.fastNlMeansDenoising(image, None, 0.8 * sigma, 5, 13)


def wls(left, right, calibration):
    # OpenCV configures this matcher for dense output. Never share it with controls.
    matcher = make_matcher(calibration)
    smoother = cv2.ximgproc.createDisparityWLSFilter(matcher)
    smoother.setLambda(8000.0)
    smoother.setSigmaColor(1.5)
    reverse = cv2.ximgproc.createRightMatcher(matcher)
    d = matcher.compute(left, right)
    other = reverse.compute(right, left)
    return disparity_pixels(smoother.filter(d, left, disparity_map_right=other))
