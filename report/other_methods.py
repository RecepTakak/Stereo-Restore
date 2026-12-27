"""Other methods on slide 13, in our own code. Copied unchanged from provenance/frozen.zip (evaluation/field15).

clahe, standardize (the local contrast filter) and dehaze repair each image alone. histogram gives the
image with less contrast the brightness distribution of the other image. dehaze follows Lisani and
Hessel, IPOL 2024, Algorithm 5 (doi:10.5201/ipol.2024.530), with the default values of Section 3.5.
"""
import cv2
import numpy as np


def byte(x):
    return np.uint8(np.clip(np.rint(x), 0, 255))


def guided(y, transmission, radius=40, eps=1e-3):
    """Scalar guided filter. The guide is intensity in the unit interval."""
    def mean(a):
        return cv2.boxFilter(a, -1, (2 * radius + 1,) * 2)

    m, t = mean(y), mean(transmission)
    cov = mean(y * transmission) - m * t
    var = np.maximum(0, mean(y * y) - m * m)
    a = cov / (var + eps)
    return mean(a) * y + mean(t - a * m)


def clahe(image):
    """Apply contrast-limited adaptive equalization independently per BGR channel."""
    adjust = cv2.createCLAHE(clipLimit=2, tileGridSize=(8, 8))
    return cv2.merge([adjust.apply(a) for a in cv2.split(image)])


def standardize(image):
    """Independent local contrast normalization, centered at 128 with 32 codes per SD."""
    h, w = image.shape[:2]
    r = min(1, 512 / h, 768 / w)
    size = round(w*r), round(h*r)
    tile = round(np.sqrt(min(size)) / 2)
    grid = tuple(round(n / tile) for n in size)

    def smooth(a):
        return cv2.GaussianBlur(cv2.resize(a, grid, interpolation=cv2.INTER_AREA), (0, 0), 1)

    z = np.float32(cv2.resize(image, size, interpolation=cv2.INTER_AREA))
    mean = smooth(z)
    gain = 32 / np.sqrt(1 + np.maximum(0, smooth(z*z) - mean*mean))
    return byte(image * cv2.resize(gain, (w, h)) + cv2.resize(128 - gain*mean, (w, h)))


def histogram(pair):
    """Map the lower-contrast camera to its partner by per-channel cumulative histograms."""
    i = int(cv2.cvtColor(pair[0], cv2.COLOR_BGR2GRAY).std() >
            cv2.cvtColor(pair[1], cv2.COLOR_BGR2GRAY).std())
    table = np.empty((256, 1, 3), np.uint8)
    for c in range(3):
        a, b = (np.bincount(im[..., c].ravel(), minlength=256).cumsum() for im in (pair[i], pair[1-i]))
        levels = np.flatnonzero(np.diff(b, prepend=0))
        table[:, 0, c] = byte(np.interp(a, b[levels], levels))
    out = list(pair)
    out[i] = cv2.LUT(pair[i], table)
    return tuple(out)


def dehaze(image):
    def dark(a):
        return cv2.erode(a.min(axis=2), np.ones((15, 15), np.uint8),
                         borderType=cv2.BORDER_REFLECT_101)

    # Average the colors at the top 0.1 percent of dark-channel locations.
    values = dark(image).ravel()
    count = max(1, values.size // 1000)
    indices = np.argsort(values, kind="stable")[-count:]
    air = image.reshape(-1, 3)[indices].mean(0)
    raw = 1 - 0.95 * dark(image / np.where(air == 0, 1, air))
    transmission = guided(image.mean(axis=2) / 255, raw, radius=30, eps=1e-4)
    return byte((image - air) / np.maximum(transmission, 0.1)[..., None] + air)
