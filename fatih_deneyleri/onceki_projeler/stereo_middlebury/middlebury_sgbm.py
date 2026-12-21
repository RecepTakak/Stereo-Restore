"""Middlebury 2014: normal, farklı pozlama ve farklı aydınlatmada SGBM."""
import argparse
import csv
import shutil
import tempfile
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import cv2
import numpy as np


BASE_URL = "https://vision.middlebury.edu/stereo/data/scenes2014/datasets"
SCENES = ("Adirondack", "Recycle", "Playtable")
RIGHT_VIEWS = {"normal": "im1.png", "exposure": "im1E.png", "lighting": "im1L.png"}


def download_scene(scene, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("calib.txt", "disp0.pfm", "im0.png", *RIGHT_VIEWS.values()):
        target = folder / name
        if target.is_file() and target.stat().st_size:
            continue
        url = f"{BASE_URL}/{scene}-perfect/{name}"
        print(f"Downloading {url}", flush=True)
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
            partial = Path(tmp.name)
        try:
            with urlopen(url, timeout=60) as response, partial.open("wb") as stream:
                shutil.copyfileobj(response, stream)
                length = response.headers.get("Content-Length")
            if length and partial.stat().st_size != int(length):
                raise OSError(f"Incomplete download: {url}")
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)


def read_middlebury_disparity(path):
    with path.open("rb") as stream:
        if stream.readline().strip() != b"Pf":
            raise ValueError(f"Expected a grayscale Middlebury PFM: {path}")
        width, height = map(int, stream.readline().split())
        little_endian = float(stream.readline()) < 0
        data = np.fromfile(stream, dtype="<f4" if little_endian else ">f4")
    # Middlebury stores disparity in pixels. The scale sign selects byte order.
    return np.flipud(data.reshape(height, width)).astype(np.float32)


def read_gray(path):
    image = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise ValueError(f"Cannot decode {path}")
    return image


def evaluate(scene, folder, out, scale):
    gt = read_middlebury_disparity(folder / "disp0.pfm")
    left = read_gray(folder / "im0.png")
    height, width = left.shape
    if gt.shape != left.shape:
        raise ValueError("Left image and disparity have different dimensions")
    size = (round(width * scale), round(height * scale))
    horizontal_scale = size[0] / width
    config = dict(line.split("=", 1) for line in
                  (folder / "calib.txt").read_text().splitlines() if "=" in line)
    disparities = 16 * int(np.ceil(int(config["ndisp"]) * horizontal_scale / 16))
    if min(size) < 5 or size[0] <= disparities + 5:
        raise ValueError("Image too small for the disparity range")
    left = cv2.resize(left, size, interpolation=cv2.INTER_AREA)
    gt = cv2.resize(gt, size, interpolation=cv2.INTER_NEAREST_EXACT) * horizontal_scale
    labeled = np.isfinite(gt) & (gt >= 0)
    if not labeled.any():
        raise ValueError("No labeled pixels")
    matcher = cv2.StereoSGBM_create(
        minDisparity=0, numDisparities=disparities, blockSize=5, P1=200, P2=800,
        uniquenessRatio=8, speckleWindowSize=50, speckleRange=2, disp12MaxDiff=1,
        preFilterCap=31, mode=cv2.STEREO_SGBM_MODE_SGBM_3WAY,
    )
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for condition, name in RIGHT_VIEWS.items():
        right = read_gray(folder / name)
        if right.shape != (height, width):
            raise ValueError(f"Image dimensions do not match: {name}")
        right = cv2.resize(right, size, interpolation=cv2.INTER_AREA)
        prediction = matcher.compute(left, right).astype(np.float32) / 16
        prediction[prediction < 0] = np.nan
        np.save(out / f"{condition}.npy", prediction)
        valid = labeled & np.isfinite(prediction)
        errors = np.abs(prediction[valid] - gt[valid])
        n = int(labeled.sum())
        rows.append(dict(scene=scene, condition=condition, n_gt=n,
                         n_valid=int(valid.sum()), mae_px=float(errors.mean()) if errors.size else np.nan,
                         bad2_pct=100 * (n - np.count_nonzero(errors <= 2)) / n,
                         coverage_pct=100 * errors.size / n))
    with (out / "metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(out / "metrics.csv")
    for row in rows:
        print("{condition:9} MAE={mae_px:.3f} px  Bad-2={bad2_pct:.2f}%  "
              "coverage={coverage_pct:.2f}%".format(**row))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenes", choices=SCENES, nargs="+", default=["Adirondack"])
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--out", type=Path, default=Path("results_exposure"))
    parser.add_argument("--scale", type=float, default=0.25)
    args = parser.parse_args()
    if not 0 < args.scale <= 1:
        parser.error("--scale must be in (0, 1]")
    for scene in args.scenes:
        folder = args.data / scene
        try:
            download_scene(scene, folder)
        except (URLError, OSError) as exc:
            raise SystemExit(f"{exc}\nManual download: {BASE_URL}/{scene}-perfect/ "
                             f"-> {folder.resolve()}") from exc
        evaluate(scene, folder, args.out / scene / f"scale_{args.scale:g}", args.scale)


if __name__ == "__main__":
    main()
