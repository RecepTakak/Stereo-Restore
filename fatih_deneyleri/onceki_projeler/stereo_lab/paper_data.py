"""Makalelerin açık etiketli bölümlerini orijinal değerlendirme çözünürlüğünde okur."""
import argparse
import csv
from functools import lru_cache
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import NamedTemporaryFile, TemporaryDirectory
from urllib.request import urlopen
from urllib.parse import urlencode
from zipfile import ZipFile

import cv2
import numpy as np

from data_io import read_image, read_pfm


COUNTS = dict(eth3d=27, kitti2012=194, kitti2015=200, middlebury2014=15, middlebury2021=24)
MB14 = set("Adirondack ArtL Jadeplant Motorcycle MotorcycleE Piano PianoL Pipes Playroom Playtable PlaytableP Recycle Shelves Teddy Vintage".split())
MB21 = set("""artroom1 artroom2 bandsaw1 bandsaw2 chess1 chess2 chess3 curule1 curule2
              curule3 ladder1 ladder2 octogons1 octogons2 pendulum1 pendulum2 podium1
              skates1 skates2 skiboots1 skiboots2 skiboots3 traproom1 traproom2""".split())
ETH = ({f"{group}_{n}{light}" for group in ("delivery_area", "electro", "playground")
        for n in (1, 2, 3) for light in "ls"}
       | {f"terrains_{n}{light}" for n in (1, 2) for light in "ls"}
       | {"facade_1s", "forest_1s", "forest_2s", "terrace_1s", "terrace_2s"})
KITTI = {
    "kitti2012": ("data_stereo_flow.zip", "colored_0", "colored_1", "disp_occ"),
    "kitti2015": ("data_scene_flow.zip", "image_2", "image_3", "disp_occ_0"),
}


@lru_cache(maxsize=8)
def _archive(path):
    # Her işçi arşivin dizinini bir kez okur. Görüntüleri diske ikinci kez yazmayız.
    return ZipFile(path)


@lru_cache(maxsize=8)
def _index(path, segment):
    # ZIP bazen bir üst klasör içerir. Anahtar training/... veya trainingH/... ile başlar.
    result = {}
    for name in _archive(path).namelist():
        parts = name.split("/")
        if segment in parts and not name.endswith("/"):
            key = "/".join(parts[parts.index(segment):])
            if key in result:
                raise ValueError(f"Birden çok arşiv girdisi: {key}")
            result[key] = name
    return result


def _bytes(path, key):
    return _archive(path).read(_index(path, key.split("/")[0])[key])


def _png(raw, mode):
    image = cv2.imdecode(np.frombuffer(raw, np.uint8), mode)
    if image is None:
        raise ValueError("PNG çözülemedi.")
    return image


def _pfm(raw):
    with BytesIO(raw) as stream:
        if stream.readline().strip() != b"Pf":
            raise ValueError("Tek kanallı PFM bekleniyor.")
        width, height = map(int, stream.readline().split())
        scale = float(stream.readline())
        data = np.frombuffer(stream.read(), "<f4" if scale < 0 else ">f4")
    # PFM'in ilk satırı görüntünün alt kenarına karşılık gelir.
    return np.flipud(data.reshape(height, width)).astype(np.float32)


def list_scenes(root: Path, dataset: str) -> list[str]:
    """Etiketli sahneleri sayar. Eksik indirmeyi tam deney olarak kabul etmez."""
    paper = root / "paper"
    if dataset in KITTI:
        filename, left, right, label = KITTI[dataset]
        expected = {f"{i:06}" for i in range(COUNTS[dataset])}
        index = _index(paper / filename, "training")
        for channel in (left, right, label):
            available = {k.split("/")[-1][:6] for k in index
                         if re.fullmatch(rf"training/{channel}/\d{{6}}_10\.png", k)}
            if available != expected:
                raise ValueError(f"{dataset}/{channel}: {len(available)} çift; {len(expected)} bekleniyor")
        scenes = expected
    elif dataset == "middlebury2014" and (paper / "MiddEval3-data-H.zip").exists():
        images = _index(paper / "MiddEval3-data-H.zip", "trainingH")
        labels = _index(paper / "MiddEval3-GT0-H.zip", "trainingH")
        scenes = {k.split("/")[1] for k in images if k.endswith("/im0.png")}
        for scene in scenes:
            for key, index in (("im1.png", images), ("calib.txt", images),
                               ("disp0GT.pfm", labels), ("mask0nocc.png", labels)):
                if f"trainingH/{scene}/{key}" not in index:
                    raise ValueError(f"{scene}: {key} bulunamadı")
    else:
        directory = root / "eth3d" if dataset == "eth3d" else paper / dataset
        scenes = {p.parent.name for p in directory.glob("*/im0.png")}
        for scene in scenes:
            folder = directory / scene
            for key in ("im1.png", "calib.txt"):
                if not (folder / key).is_file():
                    raise ValueError(f"Sahne dosyası bulunamadı: {folder / key}")
            if not any((folder / key).is_file() for key in ("disp0GT.pfm", "disp0.pfm")):
                raise ValueError(f"Etiket bulunamadı: {folder}")
    expected_ids = {"middlebury2014": MB14, "eth3d": ETH, "middlebury2021": MB21}.get(dataset)
    if len(scenes) != COUNTS[dataset] or (expected_ids is not None and scenes != expected_ids):
        raise ValueError(f"{dataset}: {len(scenes)} sahne bulundu, {COUNTS[dataset]} sahne bekleniyor.")
    return sorted(scenes)


def load_pair(root, dataset, scene):
    """Sol, sağ, sol referanslı disparite (piksel) ve SGBM arama genişliğini döndürür."""
    paper = root / "paper"
    if dataset in KITTI:
        filename, left_dir, right_dir, gt_dir = KITTI[dataset]
        path = paper / filename
        def read(channel, mode):
            return _png(_bytes(path, f"training/{channel}/{scene}_10.png"), mode)
        left, right = (read(channel, cv2.IMREAD_COLOR) for channel in (left_dir, right_dir))
        # KITTI dispariteyi 16 bit PNG'de 256 ile çarparak saklar. Sıfır etiketsizdir.
        encoded = read(gt_dir, cv2.IMREAD_UNCHANGED)
        if encoded.dtype != np.uint16:
            raise ValueError("KITTI etiketi 16 bit olmalı.")
        gt = encoded.astype(np.float32) / 256
        count = 192
    else:
        if dataset == "middlebury2014" and (paper / "MiddEval3-data-H.zip").exists():
            images = paper / "MiddEval3-data-H.zip"
            labels = paper / "MiddEval3-GT0-H.zip"
            base = f"trainingH/{scene}/"
            left, right = (_png(_bytes(images, base + f"im{i}.png"), cv2.IMREAD_COLOR) for i in (0, 1))
            gt = _pfm(_bytes(labels, base + "disp0GT.pfm"))
            calibration = _bytes(images, base + "calib.txt").decode("ascii")
        else:
            folder = (root / "eth3d" if dataset == "eth3d" else paper / dataset) / scene
            left, right = (read_image(folder / f"im{i}.png") for i in (0, 1))
            gt_file = folder / "disp0GT.pfm"
            gt = read_pfm(gt_file if gt_file.exists() else folder / "disp0.pfm")
            calibration = (folder / "calib.txt").read_text()
        # Aralığı GT'den seçmek test etiketini modele sızdırır. ETH için sabit,
        # Middlebury için sahne kalibrasyonunda yayımlanmış ndisp kullanılır.
        limit = 128 if dataset == "eth3d" else int(re.search(r"(?m)^ndisp\s*=\s*(\d+)", calibration)[1])
        count = 16 * ((limit + 15) // 16)
    if left.shape != right.shape or left.shape[:2] != gt.shape:
        raise ValueError(f"{dataset}/{scene}: sağ, sol ve etiket boyutları uyuşmuyor.")
    return left, right, gt, count


def load_noc_mask(root, scene):
    """Middlebury 2014'te her iki kamerada görülebilen etiketli pikseller."""
    paper = root / "paper"
    if (paper / "MiddEval3-data-H.zip").exists():
        raw = _bytes(paper / "MiddEval3-GT0-H.zip", f"trainingH/{scene}/mask0nocc.png")
    else:
        raw = (paper / "middlebury2014" / scene / "mask0nocc.png").read_bytes()
    # 255 her iki kamerada görünür, 128 örtülü, 0 etiketsiz pikseldir.
    return _png(raw, cv2.IMREAD_GRAYSCALE) == 255


def download_archive(paper, url):
    """Tamamlanmış arşivi korur, kesilen indirmeyi geçerli dosya gibi kaydetmez."""
    target = paper / url.rsplit("/", 1)[1]
    if target.is_file():
        return target
    with NamedTemporaryFile(dir=paper, suffix=".download", delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with urlopen(url, timeout=120) as response, temporary.open("wb") as out:
            shutil.copyfileobj(response, out, length=1024 * 1024)
            length = response.headers.get("Content-Length")
        if length and temporary.stat().st_size != int(length):
            raise OSError(f"Eksik indirme: {url}")
        if target.suffix == ".zip":
            # Merkezi dizin ve bütün arşiv üyelerinin CRC değerleri okunabilir olmalı.
            with ZipFile(temporary) as archive:
                if archive.testzip() is not None:
                    raise ValueError(f"Zip doğrulaması başarısız: {url}")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def _copy_stream(stream, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False) as out:
        temporary = Path(out.name)
    try:
        with temporary.open("wb") as out:
            shutil.copyfileobj(stream, out)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def _mirror_2021(paper):
    # Aynı Git sürümündeki dosyayı, deneyde kaydedilmiş SHA-256 özetiyle karşılaştır.
    manifest = Path(__file__).parent / "docs" / "kaynak_manifestosu.csv"
    with manifest.open(encoding="utf-8-sig", newline="") as f:
        rows = [row for row in csv.DictReader(f) if row["dataset"] == "middlebury2021"]
    if len(rows) != len(MB21) * 4:
        raise ValueError("Middlebury 2021 manifestosunda 96 dosya bekleniyor.")
    for row in rows:
        scene, name = Path(row["source_path"]).parts[-2:]
        if scene not in MB21 or name not in {"im0.png", "im1.png", "calib.txt", "disp0.pfm"}:
            raise ValueError(f"Beklenmeyen sahne dosyası: {scene}/{name}")
        target = paper / "middlebury2021" / scene / name
        digest = row["file_sha256"]
        if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == digest:
            continue
        url = (f"https://raw.githubusercontent.com/FJ-CPP/binocular_vision/{row['commit']}/"
               + row["source_path"])
        with urlopen(url, timeout=90) as response:
            raw = response.read()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"SHA-256 uyuşmuyor: {url}")
        _copy_stream(BytesIO(raw), target)


def prepare(root, dataset, source="official"):
    paper = root / "paper"
    paper.mkdir(parents=True, exist_ok=True)
    if dataset in KITTI:
        download_archive(paper, "https://s3.eu-central-1.amazonaws.com/avg-kitti/" + KITTI[dataset][0])
    elif dataset == "middlebury2014":
        for name in ("MiddEval3-data-H.zip", "MiddEval3-GT0-H.zip"):
            url = "https://vision.middlebury.edu/stereo/submit3/zip/" + name
            if source == "mirror" and not (paper / name).exists():
                # Internet Archive özgün ZIP dosyasının bir kopyasını tarihli URL ile sunar.
                with urlopen("https://archive.org/wayback/available?" + urlencode({"url": url}), timeout=60) as r:
                    snapshot = json.load(r)["archived_snapshots"]["closest"]["timestamp"]
                url = f"https://web.archive.org/web/{snapshot}id_/{url}"
            download_archive(paper, url)
    elif dataset == "middlebury2021" and source == "mirror":
        _mirror_2021(paper)
    elif dataset == "middlebury2021":
        archive = download_archive(paper, "https://vision.middlebury.edu/stereo/data/scenes2021/zip/all.zip")
        with ZipFile(archive) as source:
            for name in source.namelist():
                parts = Path(name).parts
                # Yalnız sol/sağ görüntüyü, sol etiketi ve kalibrasyonu dışarı al.
                if (len(parts) >= 2 and re.fullmatch(r"[a-zA-Z0-9_-]+", parts[-2])
                    and parts[-1] in {"im0.png", "im1.png", "calib.txt", "disp0.pfm"}):
                    with source.open(name) as stream:
                        _copy_stream(stream, paper / dataset / parts[-2] / parts[-1])
    else:
        # Windows'taki tar.exe (libarchive) 7z okuyabilir. Linux'ta bsdtar aynı işi yapar.
        tar = shutil.which("bsdtar") or shutil.which("tar")
        if not tar:
            raise RuntimeError("ETH3D arşivini açmak için bsdtar veya Windows tar.exe kurun.")
        files = {"im0.png", "im1.png", "calib.txt", "disp0GT.pfm"}
        for name in ("two_view_training.7z", "two_view_training_gt.7z"):
            archive = download_archive(paper, "https://www.eth3d.net/data/" + name)
            listing = subprocess.check_output([tar, "-tf", str(archive)], text=True).splitlines()
            members = [p for p in listing if len(Path(p).parts) >= 2
                       and not Path(p).is_absolute() and ".." not in Path(p).parts
                       and Path(p).parts[-2] in ETH and Path(p).name in files]
            if not members:
                raise ValueError(f"ETH3D arşivi beklenen dosyaları içermiyor: {archive}")
            with TemporaryDirectory(dir=paper) as stage:
                subprocess.run([tar, "-xf", str(archive.resolve()), "-C", stage, *members], check=True)
                for member in members:
                    location = Path(member)
                    with (Path(stage) / location).open("rb") as stream:
                        _copy_stream(stream, root / "eth3d" / location.parts[-2] / location.name)
    return list_scenes(root, dataset)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["download", "check"])
    parser.add_argument("--dataset", choices=COUNTS, required=True)
    parser.add_argument("--data", type=Path, default=Path("datasets"))
    parser.add_argument("--source", choices=["official", "mirror"], default="official",
                        help="Middlebury için alternatif arşiv kaynağını seçer.")
    args = parser.parse_args()
    if args.source == "mirror" and (args.command != "download" or not args.dataset.startswith("middlebury")):
        parser.error("--source mirror yalnızca Middlebury indirme komutunda kullanılabilir.")
    names = (prepare(args.data, args.dataset, args.source) if args.command == "download"
             else list_scenes(args.data, args.dataset))
    print(f"{args.dataset}: {len(names)} çift")
