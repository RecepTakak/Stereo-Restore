"""List or unpack the Princeton benchmark zip into data/princeton/extracted.

    python -I eval/princeton_extract.py list   [--data data]   inner archives and file counts
    python -I eval/princeton_extract.py tune   [--data data]   tuning scenes (scene1, scene2)
    python -I eval/princeton_extract.py hidden [--data data]   hidden scenes (scene3, scene4)

The download (data/princeton/pixel_accurate_depth_benchmark.zip) is one stored zip of 14 inner zips.
Only the left and right 8-bit images, the dense depth maps and the calibration are read, straight
from the inner zips, into data/princeton/extracted/<folder>/<file>.
"""
import argparse
import json
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath

SPLIT = json.loads((Path(__file__).resolve().parent / "split.json").read_text())
INNER = {"rgb_left_8bit": True, "rgb_right_8bit": True, "intermetric_rgb_left": True, "calibration": False}
SCENES = ("scene1", "scene2", "scene3", "scene4")


def safe(name):
    p = PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or ":" in name:
        raise ValueError(f"Unsafe member name {name!r}")
    return p


def scene_of(name):
    return next((s for s in SCENES if PurePosixPath(name).name.startswith(s)), None)


def inner(outer, folder):
    info = next(i for i in outer.infolist() if PurePosixPath(i.filename).name == folder + ".zip")
    if info.compress_type != zipfile.ZIP_STORED:
        raise ValueError(f"{folder}.zip is compressed; expected a stored inner archive")
    return zipfile.ZipFile(outer.open(info))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=("list", "tune", "hidden"))
    parser.add_argument("--data", type=Path, default=Path("data"))
    args = parser.parse_args()
    archive = args.data / "princeton/pixel_accurate_depth_benchmark.zip"
    out = args.data / "princeton/extracted"
    scenes = set(SPLIT.get(args.mode, ()))
    total = 0
    with zipfile.ZipFile(archive) as outer:
        for folder, by_scene in INNER.items():
            with inner(outer, folder) as z:
                files = [i for i in z.infolist() if not i.is_dir()]
                for i in files:
                    safe(i.filename)
                if args.mode == "list":
                    counts = Counter(scene_of(i.filename) for i in files)
                    print(f"{folder:22} {len(files):5} files {sum(i.file_size for i in files)/1e9:6.3f} GB"
                          f"  per scene {dict(counts)}")
                    continue
                count = 0
                for i in files:
                    if by_scene and scene_of(i.filename) not in scenes:
                        continue
                    path = out / folder / PurePosixPath(i.filename).name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    if path.exists() and path.stat().st_size == i.file_size:
                        continue
                    with z.open(i) as src, open(path, "wb") as dst:
                        while chunk := src.read(1 << 22):
                            dst.write(chunk)
                    count += 1
                    total += i.file_size
                print(f"{folder:22} unpacked {count} files")
    if args.mode != "list":
        print(f"unpacked {total/1e9:.3f} GB for scenes {sorted(scenes)} into {out}")


if __name__ == "__main__":
    main()
