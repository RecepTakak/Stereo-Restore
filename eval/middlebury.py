"""Paired evaluation on real Middlebury captures with changed exposure or lighting.

    python eval/middlebury.py m2014 results/new/m2014.csv
    python eval/middlebury.py cross results/new/cross.csv --scenes artroom1,chess1

Suites (see data/README.md for the folders):
  m0506  2005/2006: 9 lighting/exposure settings with both cameras equal ("same"), then a fixed
         left view against each other setting on the right ("mismatch"). Full size, range 256.
  m2014  2014: captured pair, and the right view replaced by its exposure (E) and lighting (L) variant.
  m2021  2021: every exposure with both cameras equal. A check that matched pairs are left alone.
  cross  2021: the middle exposure on one camera against the darkest or brightest on the other,
         each camera in turn.
m2014, m2021 and cross use a quarter grid with the calibrated range and score in original pixels.
m2021 and cross were the hidden test, opened once on 2026-12-15; see docs/PROTOCOL.md.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from common import evaluate, matchers, write_rows

SCALE = 4
COUNT = {"m0506": 27, "m2014": 23, "m2021": 24, "cross": 24}
DATA = Path("data")


def setup(data):
    global DATA
    DATA = data
    cv2.setNumThreads(1)


def read_pfm(path):
    with path.open("rb") as file:
        if file.readline().strip() != b"Pf":
            raise ValueError(f"Expected a greyscale PFM in {path}")
        width, height = map(int, file.readline().split())
        scale = float(file.readline())
        if min(width, height) < 1 or not np.isfinite(scale) or scale == 0:
            raise ValueError(f"Invalid PFM header in {path}")
        values = np.fromfile(file, dtype="<f4" if scale < 0 else ">f4")  # sign of scale gives byte order
    return values.reshape(height, width)[::-1]


def calib(folder):
    lines = (folder / "calib.txt").read_text(encoding="ascii").splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line)


def quarter(images, truth, cal):
    h, w = truth.shape
    size = (round(w / SCALE), round(h / SCALE))
    scale = size[0] / w
    if any(im is None or im.shape != (h, w, 3) for im in images):
        raise ValueError("Missing or incompatible view")
    pair = tuple(cv2.resize(im, size, interpolation=cv2.INTER_AREA) for im in images)
    target = cv2.resize(truth, size, interpolation=cv2.INTER_NEAREST_EXACT)
    return pair, target, dict(width=size[0], ndisp=int(np.ceil(int(cal["ndisp"]) * scale))), scale


def m0506(scene_dir):
    truth_file = next(scene_dir.rglob("disp1.png"))
    root = truth_file.parent
    truth = cv2.imread(str(truth_file), cv2.IMREAD_GRAYSCALE).astype(np.float32)
    truth[truth == 0] = np.nan

    def view(illum, exp, n):
        path = root / f"Illum{illum}" / f"Exp{exp}" / f"view{n}.png"
        im = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if im is None:
            raise FileNotFoundError(path)
        return im

    cal = dict(width=truth.shape[1], ndisp=256)
    engines = matchers(cal)
    settings = [(i, e) for i in (1, 2, 3) for e in (0, 1, 2)]
    for i, e in settings:
        yield evaluate(scene_dir.name, f"I{i}E{e}", ("same", f"I{i}E{e}", "both"),
                       (view(i, e, 1), view(i, e, 5)), truth, 1, cal, engines)
    left = view(2, 1, 1)
    for i, e in settings:
        if (i, e) != (2, 1):
            yield evaluate(scene_dir.name, f"I{i}E{e}", ("mismatch", f"I{i}E{e}", "right"),
                           (left, view(i, e, 5)), truth, 1, cal, engines)


def m2014(scene):
    folder = DATA / "middlebury" / f"{scene}-perfect"
    # The official zips hold im1E/im1L next to im1; an older download kept them in a separate folder.
    real = folder if (folder / "im1E.png").exists() else DATA / "middlebury2014real" / f"{scene}-perfect"
    left = cv2.imread(str(folder / "im0.png"), cv2.IMREAD_COLOR)
    truth = read_pfm(folder / "disp0.pfm")
    cal = calib(folder)
    for kind, path in (("captured", folder / "im1.png"), ("exposure", real / "im1E.png"),
                       ("lighting", real / "im1L.png")):
        right = cv2.imread(str(path), cv2.IMREAD_COLOR)
        pair, target, small, scale = quarter((left, right), truth, cal)
        yield evaluate(scene, "", (kind, "", "right" if kind != "captured" else "none"), pair,
                       target, scale, small, matchers(small))


def exposures(levels, cross):
    """Every matched exposure, or a fixed middle exposure against the extremes on either camera."""
    if not cross:
        for e in levels:
            yield e, e, "both"
    elif len(levels) > 1:
        middle = levels[(len(levels) - 1) // 2]
        for e in (levels[0], levels[-1]):
            if e != middle:
                yield middle, e, "right"
                yield e, middle, "left"


def m2021(scene, cross):
    folder = DATA / "middlebury2021" / scene
    truth = read_pfm(folder / "disp0.pfm")
    cal = calib(folder)
    engines = None
    for light in sorted(p for p in (DATA / "middlebury2021ambient" / scene).iterdir() if p.is_dir()):
        a, b = ({int(p.stem[4:]): p for p in light.glob(f"im{i}e*.png")} for i in (0, 1))
        if not a or a.keys() != b.keys():
            raise ValueError(f"Incomplete exposure set in {light}")
        for l, r, side in exposures(sorted(a), cross):
            images = tuple(cv2.imread(str(p)) for p in (a[l], b[r]))
            pair, target, small, scale = quarter(images, truth, cal)
            engines = engines or matchers(small)
            level = f"e{l}-e{r}" if cross else f"e{l}"
            yield evaluate(scene, f"{light.name}/{level}", (light.name[0], level, side), pair,
                           target, scale, small, engines)


def run(task):
    suite, scene = task
    trials = (m0506(scene) if suite == "m0506" else m2014(scene) if suite == "m2014"
              else m2021(scene, suite == "cross"))
    rows = list(trials)
    print(suite, getattr(scene, "name", scene), len(rows), flush=True)
    return rows


def tasks(suite):
    if suite == "m0506":
        return [(suite, p) for year in ("2005", "2006") for p in sorted((DATA / f"middlebury{year}").iterdir())
                if p.is_dir() and p.name != "zips" and not p.name.endswith(".part")]
    if suite == "m2014":
        return [(suite, p.name.removesuffix("-perfect")) for p in sorted((DATA / "middlebury").iterdir()) if p.is_dir()]
    return [(suite, p.name) for p in sorted((DATA / "middlebury2021ambient").iterdir()) if p.is_dir()]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("suite", choices=tuple(COUNT))
    parser.add_argument("out", type=Path)
    parser.add_argument("--data", type=Path, default=Path("data"), help="data folder (default: data)")
    parser.add_argument("--scenes", help="comma-separated subset of scene names")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    setup(args.data)
    items = tasks(args.suite)
    if len(items) != COUNT[args.suite]:
        raise SystemExit(f"Expected {COUNT[args.suite]} scenes for {args.suite}, found {len(items)}")
    if args.scenes:
        wanted = set(args.scenes.split(","))
        items = [t for t in items if getattr(t[1], "name", t[1]) in wanted] or parser.error("no scene selected")
    with ProcessPoolExecutor(args.jobs, initializer=setup, initargs=(args.data,)) as pool:
        write_rows(args.out, pool.map(run, items))
    print("done", args.out, len(items), "scenes")


if __name__ == "__main__":
    main()
