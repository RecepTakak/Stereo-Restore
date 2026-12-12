"""Run the unmodified algorithm functions from Jiao et al.'s source demo."""

from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "data" / "vendor"
SOURCE = VENDOR / "jointstereodn" / "Demo" / "main.cpp"
BUILD = VENDOR / "jiao_author"
EXECUTABLE = BUILD / "jiao_demo"


def wsl(*args):
    return ["wsl.exe", "-d", "Ubuntu", "--cd", str(ROOT), "--", *args]


def build():
    upstream, marker, _ = SOURCE.read_text(encoding="utf-8").partition("\nvoid main()")
    if not marker:
        raise ValueError("The released Jiao demo entry point was not found")
    upstream = upstream.replace('#include "stdafx.h"', "#include <cfloat>")
    upstream = upstream.replace("CV_BGR2GRAY", "cv::COLOR_BGR2GRAY")
    upstream = upstream.replace("CV_PCA_DATA_AS_ROW", "cv::PCA::DATA_AS_ROW")
    BUILD.mkdir(parents=True, exist_ok=True)
    (BUILD / "upstream.hpp").write_text(upstream, encoding="utf-8")
    run(wsl("bash", "-c", "g++ -O3 -std=c++17 -Idata/vendor/jiao_author methods/jiao_author.cpp "
            "-o data/vendor/jiao_author/jiao_demo $(pkg-config --cflags --libs opencv4)"), check=True)


def match(left, right, calibration, sigma):
    with TemporaryDirectory(dir=BUILD) as temporary:
        folder = Path(temporary)
        paths = [folder / f"{name}.png" for name in ("left", "right", "disparity")]
        for path, image in zip(paths, (left, right)):
            if not cv2.imwrite(str(path), image):
                raise OSError(f"Could not write {path}")
        relative = [path.relative_to(ROOT).as_posix() for path in paths]
        result = run(wsl("./" + EXECUTABLE.relative_to(ROOT).as_posix(), *relative,
                         str(int(calibration["ndisp"]) - 1), str(sigma)),
                     capture_output=True, text=True, encoding="utf-8", errors="replace")
        if result.returncode:
            raise RuntimeError(f"Jiao demo exited with {result.returncode}\n{result.stderr}")
        elapsed = next(float(line.partition("=")[2]) for line in result.stdout.splitlines()
                       if line.startswith("matching_seconds="))
        disparity = cv2.imread(str(paths[2]), cv2.IMREAD_UNCHANGED)
        if disparity is None or disparity.shape != left.shape[:2]:
            raise ValueError("The Jiao demo did not write a usable disparity map")
    result = disparity.astype(np.float32)
    result[result > np.arange(result.shape[1])] = np.nan
    return result, elapsed


if __name__ == "__main__":
    build()
