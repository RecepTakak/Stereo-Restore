"""Run field15b on a rectified stereo pair with identical SGBM settings before and after."""
import argparse
from pathlib import Path

import cv2
import numpy as np

from methods import auto_restore
from methods.core import disparity_pixels


def make_matcher(calibration):
    disparity_bound = int(calibration["ndisp"])
    num_disparities = ((disparity_bound + 15) // 16) * 16
    block_size = 5
    if disparity_bound < 1 or num_disparities + block_size // 2 >= int(calibration["width"]):
        raise ValueError("Calibration disparity range is incompatible with image width")
    return cv2.StereoSGBM_create(
        minDisparity=0,
        numDisparities=num_disparities,
        blockSize=block_size,
        P1=8 * 3 * block_size**2,
        P2=32 * 3 * block_size**2,
        disp12MaxDiff=1,
        preFilterCap=31,
        uniquenessRatio=10,
        speckleWindowSize=100,
        speckleRange=2,
        mode=cv2.STEREO_SGBM_MODE_SGBM,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    parser.add_argument("--ndisp", type=int, required=True, help="disparity range in pixels at input size")
    parser.add_argument("--out", type=Path, required=True, help="new output folder")
    args = parser.parse_args()
    raw = tuple(cv2.imread(str(path), cv2.IMREAD_COLOR) for path in (args.left, args.right))
    if any(x is None for x in raw) or raw[0].shape != raw[1].shape:
        parser.error("Supply two readable, same-size rectified images.")
    if args.out.exists():
        parser.error("Choose a new output folder to avoid overwriting existing files.")
    cal = dict(width=raw[0].shape[1], ndisp=args.ndisp)
    engine = make_matcher(cal)
    restored = auto_restore(*raw, cal)
    args.out.mkdir(parents=True)
    for side, a, b in zip(("left", "right"), raw, restored):
        if not cv2.imwrite(str(args.out / (side + ".png")), b):
            raise OSError(f"Could not save {side}")
        print(side, int(np.count_nonzero(np.any(a != b, axis=2))), "pixels changed")
    for name, pair in (("before", raw), ("after", restored)):
        d = disparity_pixels(engine.compute(*pair))
        np.save(args.out / f"{name}.npy", d)
        # Preview only, same range in both views. Black marks missing predictions.
        view = np.uint8(1 + 254 * np.clip(np.nan_to_num(d) / engine.getNumDisparities(), 0, 1))
        view[~np.isfinite(d)] = 0
        if not cv2.imwrite(str(args.out / f"{name}.png"), view):
            raise OSError(f"Could not save {name} preview")
    print("Saved", args.out)


if __name__ == "__main__":
    cv2.setNumThreads(1)
    main()
