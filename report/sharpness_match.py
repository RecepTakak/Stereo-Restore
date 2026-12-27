"""Our implementation of a published repair for stereo pairs with one blurred camera.

C. Doutre and P. Nasiopoulos, "Sharpness Matching in Stereo Images", Journal of Virtual Reality
and Broadcasting, 9(4), 2012, https://doi.org/10.20385/1860-2037/9.2012.4

It is the closest published method to MGSR that we found: it repairs the images before an
unchanged matcher and it uses both cameras. It scales the DCT coefficients of both images, so that
each frequency band has the same energy in the left and the right image. The section numbers below
are from the paper. The paper does not say how it handles colour, so there are two versions:
one gain per colour channel, or one gain from the grey image for all channels.
"""
from functools import lru_cache

import cv2
import numpy as np

BANDS = 20  # in each direction, the value that the paper recommends
STRIP = 5   # width of the edge strips in pixels


@lru_cache(maxsize=8)
def _basis(n):
    c = np.sqrt(2 / n) * np.cos(np.pi * (2 * np.arange(n) + 1) * np.arange(n)[:, None] / (2 * n))
    c[0] /= np.sqrt(2)
    return c


def _dct(a):
    return _basis(a.shape[0]) @ a @ _basis(a.shape[1]).T


def _idct(a):
    return _basis(a.shape[0]).T @ a @ _basis(a.shape[1])


def _edge_disparity(left, right, ndisp):
    """Section 2.1. Mean-removed differences, as the paper advises for different brightness."""
    w = left.shape[1]
    cost = []
    for d in range(ndisp):
        a = left[:, w - STRIP:] - right[:, w - STRIP - d:w - d]
        b = right[:, :STRIP] - left[:, d:d + STRIP]
        cost.append(np.abs(a - a.mean()).sum() + np.abs(b - b.mean()).sum())
    return int(np.argmin(cost))


def _band_index(shape):
    """Section 2.3. Band 0 is the DC coefficient alone."""
    index = []
    for n in shape:
        starts = np.rint(np.arange(BANDS + 1) * n / BANDS).astype(int)
        index.append(np.searchsorted(starts, np.arange(n), side="right") - 1)
    bands = index[0][:, None] * BANDS + index[1] + 1
    bands[0, 0] = 0
    return bands


def _gains(left, right, bands):
    """Sections 2.2 and 2.4: noise variance, signal energy per band, gains and attenuation."""
    size = BANDS * BANDS + 1
    count = np.bincount(bands.ravel(), minlength=size)
    energy, noise = [], []
    for image in (left, right):
        x = _dct(image)
        variance = (np.median(np.abs(x[-20:, -20:])) / 0.6745)**2
        total = np.bincount(bands.ravel(), (x * x).ravel(), minlength=size)
        energy.append(np.maximum(0, total - count * variance))
        noise.append(variance)
    high, low = np.maximum(*energy), np.minimum(*energy)
    floor = low + count * np.where(energy[0] < energy[1], *noise)
    attenuation = np.divide(low, floor, out=np.ones_like(low), where=floor > 0)
    return [attenuation * np.sqrt(np.divide(high, e, out=np.zeros_like(e), where=e > 0)) for e in energy]


def sharpness_match(left, right, ndisp, per_channel=True):
    """Return the two corrected BGR images."""
    pair = [im.astype(np.float64) for im in (left, right)]
    grey = [cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float64) for im in (left, right)]
    h, w = grey[0].shape
    shift = _edge_disparity(*grey, ndisp)
    bands, cropped = _band_index((h, w)), _band_index((h, w - shift))
    output = [np.empty_like(im) for im in pair]
    for c in range(3):
        if per_channel or c == 0:
            a, b = (im[..., c] for im in pair) if per_channel else grey
            gains = _gains(a[:, shift:], b[:, :w - shift], cropped)
        for i in (0, 1):
            output[i][..., c] = _idct(_dct(pair[i][..., c]) * gains[i][bands])
    return tuple(np.rint(im).clip(0, 255).astype(np.uint8) for im in output)
