"""Ortak deneyde kullanılan özgün sol/sağ görüntü dosyalarını ve etiketi kimliklendirir.

ZIP üyelerinin açılmış içeriği özetlenir. Dolayısıyla aynı PNG veya PFM farklı
bir ZIP içinde yeniden paketlense dahi dosya özeti aynı kalır. Bu kimlikler
görüntü yeniden boyutlandırılmadan önceki dosyalara aittir. Harici bir
makalenin giriş baytlarının aynı olduğunu göstermek için onun özeti de gerekir.
"""
import argparse
import csv
from hashlib import sha256
from pathlib import Path

from fatih_deneyleri.run_benchmark import write_csv
from fatih_deneyleri.stereo_data import DEFAULT_DATA, KITTI, _archive, _index

DEFAULT_OUT = Path(__file__).resolve().parent / "results" / "ortak_test"


def source_files(root, dataset, scene):
    """Değerlendiriciyle aynı yerel dosyaları veya ZIP üyelerini sırayla seç."""
    if dataset in KITTI:
        name, *channels = KITTI[dataset]
        for channel in channels:
            yield root / "paper" / name, f"training/{channel}/{scene}_10.png"
    elif dataset == "middlebury2014" and (root / "paper/MiddEval3-data-H.zip").is_file():
        for name in ("im0.png", "im1.png", "disp0GT.pfm"):
            archive = "MiddEval3-GT0-H.zip" if name.endswith(".pfm") else "MiddEval3-data-H.zip"
            yield root / "paper" / archive, f"trainingH/{scene}/{name}"
    else:
        folder = (root / "eth3d" if dataset == "eth3d" else root / "paper" / dataset) / scene
        label = "disp0GT.pfm" if (folder / "disp0GT.pfm").exists() else "disp0.pfm"
        for name in ("im0.png", "im1.png", label):
            yield folder / name, ""


def collect(root, manifest):
    for record in manifest:
        dataset, scene = record["dataset"], record["scene"]
        sources = source_files(root, dataset, scene)
        for role, (source, key) in zip(("left", "right", "truth"), sources, strict=True):
            if key:
                member = _index(source, key.partition("/")[0])[key]
                handle = _archive(source).open(member)
            else:
                member = ""
                handle = source.open("rb")
            with handle:
                digest = sha256()
                length = 0
                while block := handle.read(1 << 20):
                    digest.update(block)
                    length += len(block)
            yield dict(dataset=dataset, scene=scene, case_id=record["case_id"], role=role,
                       source=source.relative_to(root).as_posix(), member=member, bytes=length,
                       file_content_sha256=digest.hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--results", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    with (args.results / "manifest.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(collect(args.data, csv.DictReader(stream)))
    write_csv(args.results / "source_manifest.csv", rows)
    print(f"{len(rows)} kaynak kaydi")


if __name__ == "__main__":
    main()
