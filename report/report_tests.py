"""Extra tests of the final report. They use development data only and never the hidden scenes.

    python report/report_tests.py noise_blur  out/noise_blur.csv     Table 6: added noise and blur, before and after MGSR
    python report/report_tests.py filters     out/filters.csv        Table 7: published filters on the same pairs
    python report/report_tests.py check       out/check.csv          Table 5: MGSR with and without the check
    python report/report_tests.py second_pass out/second_pass.csv    Section 4.4: a second pass of MGSR
    python report/report_tests.py small_road  out/small_road.csv     Section 4.2: healthy road pairs, 384 pixels wide
    python report/report_tests.py article_setup out/article_setup.csv Section 4.2: the blur and noise of Doutre and Nasiopoulos (2012)
    python report/report_tests.py sharpness   out/sharpness.csv      Table 10: the method of Doutre and Nasiopoulos (2012) on 594 ETH3D pairs
    python report/report_tests.py sharpness_other out/other.csv     Table 9: the same method on blur, exposure, fog and rain pairs
    python report/report_tests.py real_methods out/real_methods.csv Table 9: other methods on real fog, rain and exposure pairs
    python report/report_tests.py brightness  out/brightness.csv     Slides: the motorcycle example, half size

--every 10 runs only each tenth pair, for a quick check. See data/README.md for the data folders.
small_road reads data/driving/<sunny|cloudy>/<left-image|right-image|disparity-map>-half-size.zip.
"""
import argparse
import csv
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "eval"), str(ROOT / "tests"), str(ROOT), str(ROOT / "report"), str(ROOT / "fatih_deneyleri")]

import common  # noqa: E402
import middlebury  # noqa: E402
import princeton  # noqa: E402
from damage import damage, mixtures  # noqa: E402
from methods import artifacts, auto_restore  # noqa: E402
from methods.core import disparity_pixels  # noqa: E402
from other_methods import clahe, dehaze, histogram, standardize  # noqa: E402
from sharpness_match import sharpness_match  # noqa: E402
from stereo_methods import StereoExperiment  # noqa: E402

SEED = 19631
NOISE_BLUR = [("gaussian", s, v) for s in (10, 20, 30) for v in ("one", "both")] + \
             [("blur", s, v) for s in (1, 2, 4) for v in ("one", "both")]
WEATHERS = [f"fog{v}" for v in range(20, 101, 5)] + ["rain15", "rain55"]


def setup(data):
    middlebury.setup(data)
    princeton.setup(data)


def bad2(pair, truth, scale, cal):
    return common.score(disparity_pixels(common.make_sgbm(cal).compute(*pair)) / scale, truth)["bad2"]


def errors(pair, truth, scale, cal):
    """All measures of the report, in original pixels. Bad2 counts missing answers as wrong."""
    d = disparity_pixels(common.make_sgbm(cal).compute(*pair)) / scale
    known, error = np.isfinite(truth), np.abs(d - truth)
    ok = known & np.isfinite(d)
    return d, ok, dict(bad2=100 * (known & ~(error <= 2)).sum() / known.sum(), mae=float(error[ok].mean()),
                       rmse=float(np.sqrt((error[ok]**2).mean())), cov=100 * ok.sum() / known.sum())


def scene2014(name, right="im1.png"):
    folder = middlebury.DATA / "middlebury" / f"{name}-perfect"
    if right != "im1.png" and not (folder / right).exists():
        other = middlebury.DATA / "middlebury2014real" / f"{name}-perfect" / right
    else:
        other = folder / right
    calib = middlebury.calib(folder)
    images = [cv2.imread(str(p)) for p in (folder / "im0.png", other)]
    pair, truth, cal, scale = middlebury.quarter(images, middlebury.read_pfm(folder / "disp0.pfm"), calib)
    return pair, np.where(np.isfinite(truth), truth, np.nan), cal, scale, calib


def damaged(name, index, case):
    """Add damage to both images, or to one image. The bad side alternates between the scenes."""
    kind, strength, views = case
    pair, *rest = scene2014(name)
    side = ("left", "right")[index % 2]
    if kind != "clean":
        pair = damage(pair, name, kind, strength, "both" if views == "both" else side, SEED)[0]
    return pair, side, *rest


def noise_blur(task):
    index, name, case = task
    pair, _, truth, cal, scale, calib = damaged(name, index, case)
    result = auto_restore(*pair, cal)
    focal, base, offset = float(calib["cam0"].strip("[]").split()[0]), float(calib["baseline"]), float(calib["doffs"])
    row = dict(scene=name, kind=case[0], level=case[1], views=case[2],
               edited=any((x != y).any() for x, y in zip(pair, result)))
    known = np.isfinite(truth)
    depth = focal * base / (truth + offset)
    for label, p in (("raw", pair), ("mgsr", result)):
        d, ok, e = errors(p, truth, scale, cal)
        near = ok & (np.abs(focal * base / (np.maximum(d, 0) + offset) - depth) <= .05 * depth)
        row |= {f"{label}_{k}": v for k, v in e.items()} | {f"{label}_z5": 100 * near.sum() / known.sum()}
    return [row]


def wiener(image, sigma, k):
    """Wiener filter for a known Gaussian blur, with a constant noise-to-signal ratio k."""
    h, w = image.shape[:2]
    padded = cv2.copyMakeBorder(image, 32, 32, 32, 32, cv2.BORDER_REFLECT).astype(np.float32)
    fy, fx = np.fft.fftfreq(padded.shape[0])[:, None], np.fft.rfftfreq(padded.shape[1])
    blur = np.exp(-2 * (np.pi * sigma)**2 * (fx * fx + fy * fy))
    gain = blur / (blur * blur + k)
    out = [np.fft.irfft2(np.fft.rfft2(padded[..., c]) * gain, padded.shape[:2])[32:32 + h, 32:32 + w] for c in range(3)]
    return np.stack(out, -1).round().clip(0, 255).astype(np.uint8)


def filters(task):
    """Each filter gets the true damage type, the true level and the bad side. MGSR gets nothing."""
    index, name, case = task
    kind, s, views = case
    pair, side, truth, cal, scale, _ = damaged(name, index, case)
    bad = [views == "both" or side == x for x in ("left", "right")]
    if kind == "gaussian":
        methods = {f"nlm {h}": lambda im, h=h: cv2.fastNlMeansDenoisingColored(im, None, h * s, h * s, 7, 21)
                   for h in (.2, .4, .6, .8, 1., 1.2)}
        methods |= {f"bilateral {h}": lambda im, h=h: cv2.bilateralFilter(im, 9, h * s, 3) for h in (1.5, 2.5, 4., 6.)}
    else:
        methods = {f"wiener {k}": lambda im, k=k: wiener(im, s, k) for k in (.001, .003, .01, .03)}
    return [dict(scene=name, kind=kind, level=s, views=views, method=label)
            | errors([f(im) if b else im for im, b in zip(pair, bad)], truth, scale, cal)[2]
            for label, f in methods.items()]


def load(kind, key):
    """One development pair: image pair, true disparity, calibration and scale."""
    if kind == "princeton one bad":
        scene, daytime, weather, side = key
        pair = tuple(princeton.image(s, scene, daytime, weather if s == side else "clear", 0) for s in ("left", "right"))
        return pair, princeton.target(scene), dict(width=princeton.SIZE[0], ndisp=princeton.NDISP), princeton.SCALE
    if kind == "m0506 same":
        folder, light, exposure = key
        root = next(folder.rglob("disp1.png")).parent
        truth = cv2.imread(str(root / "disp1.png"), cv2.IMREAD_GRAYSCALE).astype(np.float32)
        truth[truth == 0] = np.nan
        pair = tuple(cv2.imread(str(root / f"Illum{light}/Exp{exposure}/view{v}.png")) for v in (1, 5))
        return pair, truth, dict(width=truth.shape[1], ndisp=256), 1
    return scene2014(key, "im1E.png" if kind == "m2014 exposure" else "im1.png")[:4]


def label_of(key):
    return "/".join(str(getattr(k, "name", k)) for k in key) if isinstance(key, tuple) else key


def check(task):
    """The same code twice. The second time, the check in step 4 always says yes."""
    kind, key = task
    pair, truth, cal, scale = load(kind, key)
    row = dict(kind=kind, key=label_of(key), raw=bad2(pair, truth, scale, cal))
    original = artifacts._improves
    try:
        for name, test in (("full", original), ("nocheck", lambda *a, **k: True)):
            artifacts._improves = test
            result = auto_restore(*pair, cal)
            row[name] = bad2(result, truth, scale, cal)
            row[name + "_edit"] = any((x != y).any() for x, y in zip(result, pair))
    finally:
        artifacts._improves = original
    return [row]


def second_pass(task):
    kind, index, key = task
    if kind == "princeton one bad":
        pair, truth, cal, scale = load(kind, key)
    else:
        pair, _, truth, cal, scale, _ = damaged(key, index, kind)
    one = auto_restore(*pair, cal)
    two = auto_restore(*one, cal)
    return [dict(kind=str(kind), key=label_of(key), raw=bad2(pair, truth, scale, cal), one=bad2(one, truth, scale, cal),
                 two=bad2(two, truth, scale, cal), changed=any((x != y).any() for x, y in zip(one, two)))]


@lru_cache(maxsize=None)
def road_zip(weather, part):
    file = zipfile.ZipFile(middlebury.DATA / "driving" / weather / f"{part}-half-size.zip")
    return file, {Path(n).stem: n for n in file.namelist() if not n.endswith("/")}


def small_road(task):
    weather, frame = task

    def read(part, flag=cv2.IMREAD_COLOR):
        file, names = road_zip(weather, part)
        return cv2.imdecode(np.frombuffer(file.read(names[frame]), np.uint8), flag)

    left, right = read("left-image"), read("right-image")
    truth = read("disparity-map", cv2.IMREAD_UNCHANGED).astype(np.float32) / 256
    truth[truth == 0] = np.nan
    scale = 384 / left.shape[1]
    size = (384, round(left.shape[0] * scale))
    pair = tuple(cv2.resize(x, size, interpolation=cv2.INTER_AREA) for x in (left, right))
    truth = cv2.resize(truth, size, interpolation=cv2.INTER_NEAREST_EXACT)
    cal = dict(width=384, ndisp=int(np.ceil(128 * scale / 16) * 16))
    result = auto_restore(*pair, cal)
    return [dict(weather=weather, frame=frame, width=384, raw_bad2=bad2(pair, truth, scale, cal),
                 mgsr_bad2=bad2(result, truth, scale, cal), edited=any((x != y).any() for x, y in zip(pair, result)))]


def archive():
    with (ROOT / "results/development/eth3d.csv").open(newline="") as file:
        return list(csv.DictReader(file))


def sharpness(scene):
    """The pairs of results/development/eth3d.csv, with the grey SGBM of fatih_deneyleri/."""
    folder = middlebury.DATA / "eth3d" / scene
    clean = tuple(cv2.imread(str(folder / f"im{i}.png")) for i in (0, 1))
    truth = middlebury.read_pfm(folder / "disp0GT.pfm").copy()
    truth[~np.isfinite(truth)] = np.nan
    cases = [r for r in archive() if r["scene"] == scene]
    side = next(r["views"] for r in cases if r["kind"] == "gaussian+impulse")
    mixed = dict(mixtures(clean, scene, side, SEED))

    def grey(pair):
        return common.score(StereoExperiment(*pair, 128).predict("raw"), truth)["bad2"]

    rows = []
    for r in cases:
        kind, level, views = r["kind"], r["level"], r["views"]
        strength = int(level) if level.isdecimal() else level if "+" in kind else float(level)
        pair = mixed[kind, level, views] if "+" in kind else damage(clean, scene, kind, strength, views, SEED)[0]
        rows.append(dict(scene=scene, kind=kind, level=level, views=views, raw=grey(pair),
                         sharpness_channel=grey(sharpness_match(*pair, 128, True)),
                         sharpness_grey=grey(sharpness_match(*pair, 128, False)),
                         mgsr=grey(auto_restore(*pair, dict(width=pair[0].shape[1], ndisp=128)))))
    return rows


def sharpness_other(task):
    """The blur pairs of Table 6, and the exposure and Princeton pairs of Table 5."""
    if len(task) == 3:
        index, key, case = task
        pair, _, truth, cal, scale, _ = damaged(key, index, case)
        kind = "/".join(map(str, case))
    else:
        kind, key = task
        pair, truth, cal, scale = load(kind, key)
    results = dict(raw=pair, sharpness_channel=sharpness_match(*pair, cal["ndisp"], True),
                   sharpness_grey=sharpness_match(*pair, cal["ndisp"], False), mgsr=auto_restore(*pair, cal))
    return [dict(kind=kind, key=label_of(key)) | {k: bad2(p, truth, scale, cal) for k, p in results.items()}]


def real_methods(task):
    """Table 9. The MGSR and sharpness matching scores of these pairs are in sharpness_other.csv."""
    kind, key = task
    pair, truth, cal, scale = load(kind, key)
    results = dict(raw=pair, clahe=tuple(map(clahe, pair)), standard=tuple(map(standardize, pair)),
                   histogram=histogram(pair), haze=tuple(map(dehaze, pair)))
    return [dict(kind=kind, key=label_of(key)) | {k: bad2(p, truth, scale, cal) for k, p in results.items()}]


def article_setup(task):
    """One view with a disk blur and camera noise, on the scenes of the article that we have.

    The article uses views 1 and 3. We have views 1 and 5, so the disparities are larger here.
    """
    name, radius, variance = task
    base = next(p for y in (2005, 2006) for p in [middlebury.DATA / f"middlebury{y}" / name] if p.exists())
    root = next(base.rglob("disp1.png")).parent
    images = [cv2.imread(str(root / f"Illum2/Exp1/view{v}.png")) for v in (1, 5)]
    truth = cv2.imread(str(root / "disp1.png"), cv2.IMREAD_GRAYSCALE).astype(np.float32)
    truth[truth == 0] = np.nan
    size = (images[0].shape[1] // 3, images[0].shape[0] // 3)
    pair = [cv2.resize(x, size, interpolation=cv2.INTER_AREA) for x in images]
    truth = cv2.resize(truth, size, interpolation=cv2.INTER_NEAREST_EXACT) / 3
    left = pair[0].astype(np.float32)
    if radius:  # disk with eight samples per pixel
        q = np.arange(-radius * 8 - 3, radius * 8 + 4) / 8
        disk = np.float32(q[:, None]**2 + q**2 <= radius * radius)
        index = np.clip(np.rint(q).astype(int) + radius + 1, 0, 2 * radius + 2)
        kernel = np.zeros((2 * radius + 3,) * 2, np.float32)
        np.add.at(kernel, (index[:, None], index[None]), disk)
        left = cv2.filter2D(left, -1, kernel / kernel.sum(), borderType=cv2.BORDER_REPLICATE)
    cal = dict(width=size[0], ndisp=96)

    def bad1(p):
        return common.score(disparity_pixels(common.make_sgbm(cal).compute(*p)), truth)["bad1"]

    runs = []
    for seed in (11, 23, 37) if variance else (0,):
        noise = np.random.default_rng(seed).normal(0, variance**.5, left.shape) if variance else 0
        view = (np.rint(left + noise).clip(0, 255).astype(np.uint8), pair[1])
        result = auto_restore(*view, cal)
        runs.append((bad1(view), bad1(sharpness_match(*view, 96, True)), bad1(sharpness_match(*view, 96, False)),
                     bad1(result), any((a != b).any() for a, b in zip(view, result))))
    names = ("raw", "sharpness_channel", "sharpness_grey", "mgsr", "edited")
    return [dict(scene=name, radius=radius, noise_variance=variance) | dict(zip(names, np.mean(np.array(runs, float), 0)))]


def brightness(right):
    """Motorcycle at half size: the normal right photo, or the one with the other exposure."""
    folder = middlebury.DATA / "middlebury/Motorcycle-perfect"
    other = folder / right if (folder / right).exists() else middlebury.DATA / "middlebury2014real/Motorcycle-perfect" / right
    truth = middlebury.read_pfm(folder / "disp0.pfm")
    truth = np.where(np.isfinite(truth), truth, np.nan).astype(np.float32)
    size = (truth.shape[1] // 2, truth.shape[0] // 2)
    pair = [cv2.resize(cv2.imread(str(p)), size, interpolation=cv2.INTER_AREA) for p in (folder / "im0.png", other)]
    truth = cv2.resize(truth, size, interpolation=cv2.INTER_NEAREST_EXACT) / 2
    cal = dict(width=size[0], ndisp=int(np.ceil(int(middlebury.calib(folder)["ndisp"]) / 2)))
    return [dict(right=right, raw=bad2(pair, truth, 1, cal), mgsr=bad2(auto_restore(*pair, cal), truth, 1, cal))]


def tasks(suite, data):
    if suite == "sharpness":
        return sorted({r["scene"] for r in archive()})
    if suite == "brightness":
        return ["im1.png", "im1E.png"]
    if suite == "article_setup":
        return [(n, r, v) for v in (0, 2) for r in (0, 1, 2, 3)
                for n in ("Art", "Laundry", "Moebius", "Reindeer", "Aloe", "Baby1", "Rocks1")]
    if suite == "real_methods":
        return [t for t in tasks("check", data) if t[0] in ("m2014 exposure", "princeton one bad")]
    if suite == "sharpness_other":
        return [t for t in tasks("noise_blur", data) if t[2][0] == "blur"] + \
            [t for t in tasks("check", data) if t[0] in ("m2014 exposure", "princeton one bad")]
    scenes = sorted(p.name[:-8] for p in (data / "middlebury").glob("*-perfect"))
    if suite in ("noise_blur", "filters"):
        cases = ([("clean", 0, "none")] if suite == "noise_blur" else []) + NOISE_BLUR
        return [(i, n, c) for c in cases for i, n in enumerate(scenes)]
    if suite == "small_road":
        return [(w, f) for w in ("sunny", "cloudy") for f in sorted(road_zip(w, "left-image")[1])[::5]]
    if suite == "second_pass":
        cases = (("gaussian", 20, "one"), ("gaussian", 20, "both"), ("blur", 2, "one"), ("blur", 2, "both"))
        return [(c, i, n) for c in cases for i, n in enumerate(scenes)] + [
            ("princeton one bad", 0, (s, d, w, q)) for s in ("scene1", "scene2") for d in ("day", "night")
            for w in ("fog20", "fog40", "fog60", "fog80", "rain15") for q in ("left", "right")]
    old = [p for y in (2005, 2006) for p in sorted((data / f"middlebury{y}").iterdir())
           if p.is_dir() and p.name != "zips" and list(p.rglob("disp1.png"))]
    return [(k, n) for k in ("m2014 clean", "m2014 exposure") for n in scenes] + [
        ("princeton one bad", (s, d, w, q)) for s in ("scene1", "scene2") for d in ("day", "night")
        for w in WEATHERS for q in ("left", "right")] + [
        ("m0506 same", (z, i, e)) for z in old for i in (1, 2, 3) for e in (0, 1, 2)]


SUITES = dict(noise_blur=noise_blur, filters=filters, check=check, second_pass=second_pass, small_road=small_road,
              sharpness=sharpness, sharpness_other=sharpness_other,
              real_methods=real_methods, article_setup=article_setup, brightness=brightness)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("suite", choices=tuple(SUITES))
    parser.add_argument("out", type=Path)
    parser.add_argument("--data", type=Path, default=Path("data"), help="data folder (default: data)")
    parser.add_argument("--every", type=int, default=1, help="run only each n-th pair")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    setup(args.data)
    with ProcessPoolExecutor(args.jobs, initializer=setup, initargs=(args.data,)) as pool:
        rows = [row for part in pool.map(SUITES[args.suite], tasks(args.suite, args.data)[::args.every]) for row in part]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as file:
        writer = csv.DictWriter(file, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print("done", args.out, len(rows), "rows")


if __name__ == "__main__":
    main()
