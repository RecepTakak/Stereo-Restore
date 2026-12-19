"""Shared scoring: the same SGBM and StereoBM run on the raw pair and on the restored pair.

Bad2 is the percentage of known ground-truth pixels whose estimate is missing or more than
2 px wrong, in original-resolution pixels. Lower is better.
"""
import sys
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # the plug-in lives at the repo root

from methods import auto_restore  # noqa: E402
from methods.core import disparity_pixels  # noqa: E402


def make_sgbm(cal):
    """The fixed SGBM used in every experiment (same as run.py)."""
    bound = int(cal["ndisp"])
    count = ((bound + 15) // 16) * 16
    block = 5
    if bound < 1 or count + block // 2 >= int(cal["width"]):
        raise ValueError("Calibration disparity range is incompatible with image width")
    return cv2.StereoSGBM_create(minDisparity=0, numDisparities=count, blockSize=block,
                                 P1=8 * 3 * block**2, P2=32 * 3 * block**2, disp12MaxDiff=1,
                                 preFilterCap=31, uniquenessRatio=10, speckleWindowSize=100,
                                 speckleRange=2, mode=cv2.STEREO_SGBM_MODE_SGBM)


def matchers(cal):
    """SGBM on colour and StereoBM (15 px block) on grey, with the same disparity range."""
    sgbm = make_sgbm(cal)
    return sgbm, cv2.StereoBM_create(sgbm.getNumDisparities(), 15)


def match(pair, engines):
    sgbm, bm = engines
    grey = [cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) for im in pair]
    return sgbm.compute(*pair), bm.compute(*grey)


def score(pred, truth):
    """Error rates in percent of known truth pixels. Missing estimates count as errors."""
    if pred.shape != truth.shape:
        raise ValueError("Mismatched prediction and reference grids")
    known = np.isfinite(truth)
    error = abs(pred - truth)
    good = known & np.isfinite(error)
    total = int(known.sum())
    if not total:
        raise ValueError("Reference has no finite samples")
    return dict(bad2=100 * int((known & ~(error <= 2)).sum()) / total,
                bad1=100 * int((known & ~(error <= 1)).sum()) / total,
                coverage=100 * int(good.sum()) / total,
                mae=float(error[good].mean(dtype=np.float64)) if good.any() else "",
                pixels=total)


def evaluate(scene, frame, case, pair, truth, scale, cal, engines):
    """One CSV row: what the plug-in changed, and both matchers before ("raw") and after ("auto").

    truth holds disparities in original pixels on the grid of pair; scale is grid width / original width.
    """
    kind, level, views = case
    before = tuple(im.copy() for im in pair)
    start = perf_counter()
    restored = auto_restore(*pair, cal)
    elapsed = perf_counter() - start
    if any(not np.array_equal(x, y) for x, y in zip(before, pair)):
        raise AssertionError("Restoration modified an input")
    changes = [np.any(x != y, axis=2) for x, y in zip(before, restored)]
    row = dict(scene=scene, frame=frame, kind=kind, level=level, views=views,
               changed_left=bool(changes[0].any()), changed_right=bool(changes[1].any()),
               filter_s=elapsed, edited=sum(int(c.sum()) for c in changes))
    raw_maps = match(before, engines)
    auto_maps = raw_maps if not any(m.any() for m in changes) else match(restored, engines)
    for label, maps in (("raw", raw_maps), ("auto", auto_maps)):
        for name, fixed in zip(("sgbm", "bm"), maps):
            values = score(disparity_pixels(fixed) / scale, truth)
            row.update({f"{label}_{name}_{metric}": value for metric, value in values.items()})
    return row


def write_rows(out, groups):
    """Write rows from an iterator of row lists to out.partial, then rename to out when complete."""
    import csv

    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_suffix(".partial")
    writer = None
    with partial.open("w", newline="", encoding="utf-8") as f:
        for rows in groups:
            if not rows:
                raise ValueError("A task produced no rows")
            if writer is None:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]))
                writer.writeheader()
            writer.writerows(rows)
            f.flush()
    partial.replace(out)
