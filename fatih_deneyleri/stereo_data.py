"""Beş etiketli stereo veri kümesini ve kontrollü giriş bozulmalarını hazırlar.

Dosya biçimlerini okumak için stereo_lab/paper_data.py içinde doğrulanmış
okuyucular kullanılır. Son klasör bağımsız taşınabilsin diye yalnız gerekli
okuma fonksiyonları buraya alınmıştır. İndirme veya veri değiştirme yapılmaz.
"""
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import hashlib
import os
import re
from zipfile import ZipFile

import cv2
import numpy as np


def default_data_dir():
    """Açık veri yolunu, temiz proje düzenini veya önceki yerel veri kökünü seçer."""
    configured = os.environ.get("STEREO_DATA_DIR")
    if configured:
        return Path(configured).expanduser().resolve()
    project = Path(__file__).resolve().parents[1]
    current = project / "datasets"
    previous = project.parent / "stereo_lab" / "datasets"
    if current.is_dir() or not previous.is_dir():
        return current
    return previous


DEFAULT_DATA = default_data_dir()
THRESHOLDS = {"middlebury2014": 2, "middlebury2021": 2, "eth3d": 1, "kitti2012": 3, "kitti2015": 3}
CONDITIONS = ("clean", "blur", "contrast", "noise", "exposure", "mixed")


def read_image(path):
    """Windows'ta Unicode proje yollarını da destekleyen renkli PNG okuyucu."""
    return _png(Path(path).read_bytes(), cv2.IMREAD_COLOR)


def read_pfm(path):
    """Middlebury / ETH3D etiketlerini tek kanallı kayan noktaya çevirir."""
    return _pfm(Path(path).read_bytes())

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




@dataclass
class StereoPair:
    """Görüntüler çalışma ızgarasında; etiketin BİRİMİ özgün yatay pikseldir."""
    left: np.ndarray
    right: np.ndarray
    truth: np.ndarray
    scale: float
    count: int
    original_width: int
    original_height: int


def load_scene(root, dataset, scene, max_width=384):
    """Görüntüleri alan ortalamasıyla, etiketi en yakın komşuyla küçült."""
    left, right, gt, calibrated_count = load_pair(Path(root), dataset, scene)
    h, w = gt.shape
    if max_width < 0:
        raise ValueError("max_width negatif olamaz; 0, tam girdi boyutunu korur.")
    width = min(w, max_width) if max_width else w
    scale = width / w
    size = width, max(1, round(h * scale))
    if width != w:
        left, right = (cv2.resize(im, size, interpolation=cv2.INTER_AREA) for im in (left, right))
        # Aradeğerleme etiketsiz sınırlar ve bitişik derinlikleri karıştırmamalı.
        gt = cv2.resize(gt, size, interpolation=cv2.INTER_NEAREST_EXACT)
    count = max(16, 16 * int(np.ceil(calibrated_count * scale / 16)))
    if count + 9 >= width:
        raise ValueError(f"Arama aralığı {count}, seçilen genişlik {width} için uygun değil.")
    return StereoPair(left, right, gt, scale, count, w, h)


def scene_seed(seed, dataset, scene):
    """Python hash() rastgeleliği olmadan sahne başına tekrarlanabilir tohum."""
    return int.from_bytes(hashlib.sha256(f"{seed}/{dataset}/{scene}".encode()).digest()[:8], "big")


def make_condition(left, right, condition, scene_seed=42):
    """Yalnız sol görüntüyü değiştirir. Doğru bölge maskesi yalnız ölçüme gider.

    Yerel işlemler tam görüntüde hesaplanıp aynı merkezi dikdörtgene yazılır.
    exposure, yerel kontrasttan ayrı olarak, tüm sol kameranın gamma ve ofsetini
    değiştirir. Bütün yöntemler aynı görüntü çiftini görür.
    """
    if condition not in CONDITIONS:
        raise ValueError(f"Bilinmeyen koşul: {condition}")
    if condition == "clean":
        return left, right, None
    if condition == "exposure":
        lut = np.clip(np.rint(255 * (np.arange(256) / 255) ** 1.45 + 7), 0, 255).astype('uint8')
        return cv2.LUT(left, lut), right, np.ones(left.shape[:2], dtype=bool)
    h, w = left.shape[:2]
    roi = np.zeros((h, w), dtype=bool)
    roi[h//4:(3*h)//4, w//3:(3*w)//4] = True
    data = left
    if condition in ("blur", "mixed"):
        data = cv2.GaussianBlur(data, (0, 0), 2.5)
    if condition in ("contrast", "mixed"):
        data = (data.astype(np.float32) - 128) * 0.35 + 128
    if condition in ("noise", "mixed"):
        rng = np.random.default_rng(scene_seed)
        data = data.astype(np.float32) + rng.normal(0, 25, data.shape)
    damaged = left.copy()
    damaged[roi] = np.rint(data[roi]).clip(0, 255).astype(np.uint8)
    return damaged, right, roi


def sampled_scenes(root, dataset, limit, seed):
    """Tamamı istenmezse ad sırasını dilimlere ayırıp her dilimden bir çift seç."""
    all_ids = list_scenes(Path(root), dataset)
    if limit <= 0 or limit >= len(all_ids):
        return all_ids
    rng = np.random.default_rng(scene_seed(seed, dataset, "selection"))
    return [str(rng.choice(chunk)) for chunk in np.array_split(all_ids, limit)]
