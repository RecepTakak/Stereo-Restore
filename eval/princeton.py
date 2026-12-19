"""Paired evaluation on the Princeton Pixel-Accurate Depth Benchmark (real fog and rain).

    python eval/princeton.py results/new/princeton.csv                    tuning scenes, shots 0 and 5
    python eval/princeton.py out.csv --split hidden --shots 0,1,2,3,4,5,6,7,8,9
    python eval/princeton.py out.csv --scenes scene1 --settings clear,fog60,rain15 --shots 0

Run eval/princeton_extract.py first. For each scene, daytime and shot:
  clear     both cameras clear: the check that clean pairs are left alone
  captured  both cameras in the same fog or rain
  one_bad   one camera clear, the other in fog or rain, each side in turn. The rig and the scene
            are static, and the benchmark has one depth map per scene.
Images are area-resampled to half resolution. Bad2 is scored in original pixels inside the
benchmark's evaluation crop. The hidden scenes (3 and 4) were opened once, on 2026-12-15, for the
frozen version; see docs/PROTOCOL.md.
"""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from common import evaluate, matchers, write_rows

SPLIT = json.loads((Path(__file__).resolve().parent / "split.json").read_text())
BFL = 0.202993 * 2355.722801  # benchmark baseline (m) times focal length (px), from its Evaluator.py
CROP = (270, 20, 20, 170)     # benchmark evaluation crop in original pixels: top, right, bottom, left
SHAPE = (1024, 1920)
SCALE = 0.5
SIZE = (round(SHAPE[1] * SCALE), round(SHAPE[0] * SCALE))
NDISP = 64  # half-resolution search range, fixed for all scenes, chosen on the tuning scenes only
DAYTIMES = ("day", "night")
WEATHERS = tuple(f"fog{v}" for v in range(20, 101, 5)) + ("rain15", "rain55")
DATA = Path("data")


def setup(data):
    global DATA
    DATA = data
    cv2.setNumThreads(1)


@lru_cache(maxsize=4)
def target(scene):
    """Disparity in original pixels on the half-resolution grid, NaN where unknown or outside the crop."""
    d = np.load(DATA / "princeton/extracted/intermetric_rgb_left" / f"{scene}.npz")["arr_0"].astype(np.float32)
    if d.shape != SHAPE:
        raise ValueError(f"Unexpected depth shape {d.shape} for {scene}")
    disp = np.full(SHAPE, np.nan, np.float32)
    known = np.isfinite(d) & (d > 0)
    disp[known] = BFL / d[known]
    t, r, b, l = CROP
    inside = np.zeros(SHAPE, bool)
    inside[t:SHAPE[0] - b, l:SHAPE[1] - r] = True
    disp[~inside] = np.nan
    return cv2.resize(disp, SIZE, interpolation=cv2.INTER_NEAREST_EXACT)


def image(side, scene, daytime, weather, shot):
    path = DATA / f"princeton/extracted/rgb_{side}_8bit" / f"{scene}_{daytime}_{weather}_{shot}.png"
    im = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if im is None or im.shape != SHAPE + (3,):
        raise FileNotFoundError(f"Missing or unexpected image {path}")
    return cv2.resize(im, SIZE, interpolation=cv2.INTER_AREA)


def run(task):
    scene, daytime, shot, setting = task
    truth = target(scene)
    cal = dict(width=SIZE[0], ndisp=NDISP)
    engines = matchers(cal)
    clear = tuple(image(s, scene, daytime, "clear", shot) for s in ("left", "right"))
    if setting == "clear":
        cases = [(("clear", "clear", "none"), clear)]
    else:
        bad = tuple(image(s, scene, daytime, setting, shot) for s in ("left", "right"))
        cases = [(("captured", setting, "both"), bad),
                 (("one_bad", setting, "right"), (clear[0], bad[1])),
                 (("one_bad", setting, "left"), (bad[0], clear[1]))]
    rows = [evaluate(scene, f"{daytime}/{shot}", case, pair, truth, SCALE, cal, engines) for case, pair in cases]
    print(scene, daytime, shot, setting, flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--data", type=Path, default=Path("data"), help="data folder (default: data)")
    parser.add_argument("--split", choices=("tune", "hidden"), default="tune")
    parser.add_argument("--scenes", help="comma-separated subset of the split's scenes")
    parser.add_argument("--shots", default="0,5", help="comma-separated shot indices 0-9 (default 0,5)")
    parser.add_argument("--settings", help="comma-separated subset of: clear " + " ".join(WEATHERS))
    parser.add_argument("--jobs", type=int, default=8)
    args = parser.parse_args()
    scenes = SPLIT[args.split]
    if args.scenes:
        scenes = [s for s in args.scenes.split(",") if s in scenes] or parser.error("no scene of this split selected")
    settings = ("clear",) + WEATHERS
    if args.settings:
        settings = [s for s in args.settings.split(",") if s in settings] or parser.error("no valid setting")
    shots = [int(s) for s in args.shots.split(",")]
    tasks = [(scene, daytime, shot, setting) for scene in scenes for daytime in DAYTIMES for shot in shots
             for setting in settings]
    with ProcessPoolExecutor(args.jobs, initializer=setup, initargs=(args.data,)) as pool:
        write_rows(args.out, pool.map(run, tasks))
    print("done", args.out, len(tasks), "tasks")


if __name__ == "__main__":
    main()
