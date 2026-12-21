"""Görüntü kılavuzlu ağırlıklı medyanla aykırı sol dispariteleri düzeltir."""

from __future__ import annotations

import cv2
import numpy as np


def edge_weighted_median(
    left: np.ndarray,
    disparity: np.ndarray,
    *,
    min_jump: float = 2.0,
    sigma_gray: float = 18.0,
) -> np.ndarray:
    """Yerel çoğunlukla uyuşmayan geçerli dispariteleri yeniden değerlendir.

    left, disparite ile aynı ızgarada uint8 gri veya OpenCV sıralı BGR görüntüdür.
    disparity sol görünüme göre çalışma piksellerindedir. Eksik gözlem NaN ile
    kodlanır. Çıktı yeni bir float32 haritadır; eksik değerler doldurulmaz.
    min_jump çalışma pikseli, sigma_gray 8 bit yoğunluk seviyesi cinsindendir.

    Yaklaşım Ma ve ark. (ICCV 2013) çalışmasındaki görüntü kılavuzlu ağırlıklı
    medyandan esinlenir. Burada yalnız 3x3 komşuluktaki adayları sıralarız.
    """
    if left.dtype != np.uint8:
        raise ValueError("Kılavuz görüntü uint8 olmalı.")
    if left.ndim == 2:
        gray = left
    elif left.ndim == 3 and left.shape[2] == 3:
        gray = cv2.cvtColor(left, cv2.COLOR_BGR2GRAY)
    else:
        raise ValueError("Sol görüntü tek kanallı veya BGR olmalı.")
    if disparity.shape != gray.shape or not gray.size:
        raise ValueError("Disparite ve görüntü aynı, boş olmayan ızgarada olmalı.")
    if not np.isfinite([min_jump, sigma_gray]).all() or min_jump <= 0 or sigma_gray <= 0:
        raise ValueError("Eşik ve yoğunluk ölçeği pozitif ve sonlu olmalı.")

    disp = np.asarray(disparity, dtype=np.float32)
    out = disp.copy()
    out[~np.isfinite(disp)] = np.nan
    h, w = gray.shape
    # Sınırdan örnek üretmiyoruz; destek penceresi görüntü içine sığmalı.
    if h < 3 or w < 3:
        return out
    disp_windows = np.lib.stride_tricks.sliding_window_view(disp, (3, 3))
    gray_windows = np.lib.stride_tricks.sliding_window_view(gray, (3, 3))
    spatial = np.array([0.61, 0.78, 0.61, 0.78, 1.0, 0.78, 0.61, 0.78, 0.61],
                       dtype=np.float32)
    # Büyük karelerde yalnız 64 satırlık ara dizileri aynı anda bellekte tut.
    for y in range(0, h - 2, 64):
        end = min(y + 64, h - 2)
        centers = disp[y + 1:end + 1, 1:-1]
        window = disp_windows[y:end]
        valid = np.isfinite(window)
        with np.errstate(invalid="ignore"):
            disagree = valid & (np.abs(window - centers[..., None, None]) > min_jump)
        # En az beş komşu merkezle çelişmiyorsa merkez değerini koru.
        row, col = np.nonzero(np.isfinite(centers) & (disagree.sum(axis=(-2, -1)) >= 5))
        if row.size == 0:
            continue
        neighbors = window[row, col].reshape(-1, 9)
        guide = gray_windows[y:end][row, col].reshape(-1, 9).astype(np.float32)
        # Parlaklığı merkeze benzeyen komşuların oyu güçlenir.
        difference = guide - guide[:, 4:5]
        weights = spatial * np.exp(-0.5 * (difference / sigma_gray) ** 2)
        weights[~np.isfinite(neighbors)] = 0.0
        order = np.argsort(neighbors, axis=1)
        ordered = np.take_along_axis(neighbors, order, axis=1)
        votes = np.take_along_axis(weights, order, axis=1).cumsum(axis=1)
        median_pos = np.argmax(votes >= 0.5 * votes[:, -1:], axis=1)
        proposal = ordered[np.arange(row.size), median_pos]
        # Eşiği geçmeyen ufak farklar subpiksel tahmini gereksiz yere değiştirmesin.
        accept = np.abs(proposal - centers[row, col]) > min_jump
        out[y + 1 + row[accept], 1 + col[accept]] = proposal[accept]
    return out
