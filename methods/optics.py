"""Blind Gaussian and disk blur estimates, followed by regularized inversion."""
from functools import cache

import cv2
import numpy as np


def match_bandwidth(image, width):
    """Apply the partner's point spread function and return its noise gain."""
    if not width:
        return image, 1
    radius = int(np.ceil(3 * width if width > 0 else -width))
    q = np.arange(-radius, radius+1)**2
    d2 = q[:, None] + q
    kernel = np.float32(np.exp(-d2 / (2 * width**2)) if width > 0 else d2 <= width**2)
    kernel /= kernel.sum()
    return cv2.filter2D(image, cv2.CV_32F, kernel), np.linalg.norm(kernel)


def _response(shape, width):
    """Positive width denotes Gaussian sigma. Negative width denotes disk radius."""
    h, w = shape
    x = np.fft.fftfreq(w).astype(np.float32)
    y = np.fft.fftfreq(h).astype(np.float32)[:, None]
    if width > 0:
        return np.exp(-2 * (np.pi * width)**2 * (x*x + y*y))
    disk = np.float32((x*w)**2 + (y*h)**2 <= width**2 + 1e-4)
    return cv2.dft(disk / disk.sum(), flags=cv2.DFT_COMPLEX_OUTPUT)[..., 0]


_SIZE = 256
_FREQ = np.arange(_SIZE // 2)
_WIDTHS = np.r_[np.arange(0, 6.01, 0.125), -np.arange(2, 13)]


@cache
def _bins():
    k = _SIZE * np.fft.fftfreq(_SIZE)
    bins = np.rint(np.hypot(k[:, None], k)).astype(np.int32).ravel()
    return bins, np.bincount(bins)


def _radial(power):
    bins, count = _bins()
    return (np.bincount(bins, power.ravel()) / count)[:_SIZE // 2]


def _spectrum(image):
    """Mean power in concentric frequency rings from four windowed crops."""
    h, w = image.shape[:2]
    size = min(h, w, _SIZE)
    window = np.hanning(size).astype(np.float32)
    window = window[:, None] * window
    power = np.zeros((_SIZE, _SIZE), np.float32)
    signal = np.zeros_like(power)
    for y in ((h - size) // 4, 3 * (h - size) // 4):
        for x in ((w - size) // 4, 3 * (w - size) // 4):
            patch = cv2.cvtColor(image[y:y+size, x:x+size], cv2.COLOR_BGR2GRAY)
            signal[:size, :size] = window * (patch.astype(np.float32) - np.float32(patch.mean()))
            a, b = cv2.split(cv2.dft(signal, flags=cv2.DFT_COMPLEX_OUTPUT))
            power += a*a + b*b
    return _radial(power) / (4 * (window**2).sum())


@cache
def _profiles():
    return np.array([_radial(_response((_SIZE, _SIZE), r)**2) if r < 0 else
                     np.exp(-(2 * np.pi * r * _FREQ / _SIZE)**2) for r in _WIDTHS])


def _fit(power, reference=None):
    """Fit relative to the other view, or to the power-law falloff of natural images."""
    if reference is None:
        reference = (_FREQ.clip(1) / 10)**-np.arange(1.5, 4.1, 0.5)[:, None]
    model = np.atleast_2d(reference)[:, None] * _profiles()
    # Quantization variance is 1/12 for a unit step. Downweight bins near the floor.
    floor = np.clip(np.median(power[-13:]), 0.04, 0.12)
    gain = np.median((power[5:14] - floor) / model[..., 5:14].clip(1e-8), axis=-1)
    error = np.abs(np.log((model * gain[..., None].clip(0) + floor) / power.clip(0.001)))
    cost = (error * power / (power + 4 * floor))[..., 5:118].mean(-1).min(0)
    best = cost.argmin()
    if _WIDTHS[best] < 0:
        # A disk has a spectral zero at ~0.61/r cycles per pixel, then a second lobe.
        k = round(0.61 * _SIZE / -_WIDTHS[best])
        if np.median(power[round(1.18*k):round(1.45*k)]) <= min(power[k-2:k+3]):
            best = cost[_WIDTHS >= 0].argmin()
    elif np.median(power[-13:]) > 2 / 12:
        return 0, 1
    return float(_WIDTHS[best]), cost[best] / max(cost[0], 1e-8)


def estimate_blur(pair):
    """Require evidence in each view for shared blur, or a strong relative fit for one."""
    if min(pair[0].shape[:2]) < 64:
        return 0, 0
    spectra = tuple(map(_spectrum, pair))
    absolute = tuple(map(_fit, spectra))
    if all(abs(w) > 1 and ratio < 0.5 for w, ratio in absolute):
        a, b = (fit[0] for fit in absolute)
        return ((a + b) / 2,) * 2 if a > 0 and b > 0 else (a, b)
    for i, (width, ratio) in enumerate(absolute):
        if abs(width) >= 0.625 and ratio < 0.5:
            relative, loss = _fit(spectra[i], spectra[1-i])
            if abs(relative) >= 0.625 and loss < 0.25:
                return (relative, 0) if i == 0 else (0, relative)
    return 0, 0


def deblur(image, width, regularizer):
    """Wiener inversion with a reflected border and unit gain at DC."""
    if not width:
        return image
    h, w = image.shape[:2]
    rows, cols = cv2.getOptimalDFTSize(h + 64), cv2.getOptimalDFTSize(w + 64)
    padded = cv2.copyMakeBorder(image, 32, rows-h-32, 32, cols-w-32, cv2.BORDER_REFLECT)
    response = _response((rows, cols), width)
    inverse = (1 + regularizer) * response / (response**2 + regularizer)
    output = np.empty_like(image)
    for i, channel in enumerate(cv2.split(padded)):
        fourier = cv2.dft(np.float32(channel), flags=cv2.DFT_COMPLEX_OUTPUT)
        fourier *= inverse[..., None]
        result = cv2.idft(fourier, flags=cv2.DFT_REAL_OUTPUT | cv2.DFT_SCALE)
        output[..., i] = np.rint(result[32:32+h, 32:32+w]).clip(0, 255)
    return output
