"""Middlebury 2014 perfect çiftleri, PFM okuma ve kalibre edilmiş nokta bulutu."""
from pathlib import Path
import shutil
import urllib.request
import re
import cv2
import numpy as np

URL = "https://vision.middlebury.edu/stereo/data/scenes2014/datasets"
FILES = ("im0.png", "im1.png", "disp0.pfm", "calib.txt")


def download(root, name):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError("Geçersiz sahne adı")
    folder = root / name
    folder.mkdir(parents=True, exist_ok=True)
    for item in FILES:
        target = folder / item
        if target.exists():
            continue
        source = f"{URL}/{name}-perfect/{item}"
        print("İndiriliyor", source, flush=True)
        # İndirme tamamlandığında geçici dosyaya asıl adını ver.
        part = target.with_suffix(".part")
        try:
            with urllib.request.urlopen(source, timeout=90) as response, part.open("wb") as f:
                shutil.copyfileobj(response, f)
            part.replace(target)
        finally:
            part.unlink(missing_ok=True)
    return folder


def read_pfm(path):
    with path.open("rb") as f:
        if f.readline().strip() != b"Pf":
            raise ValueError(f"Gri PFM bekleniyordu: {path}")
        w, h = map(int, f.readline().split())
        scale = float(f.readline())
        # PFM başlığındaki negatif ölçek küçük uçlu, pozitif ölçek büyük uçlu bayt sırasını belirtir.
        data = np.fromfile(f, "<f4" if scale < 0 else ">f4")
    # PFM satırları alttan başlar. Sol üst kökenli görüntüyle hizalamak için satırları ters çevir.
    return np.flipud(data.reshape(h, w)).astype(np.float32)


def read_image(path):
    # Dosyayı önce bayt dizisine alarak Windows'ta Türkçe karakterli yolları da okuyabil.
    image = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Görüntü okunamadı: {path}")
    return image


def load_scene(folder, factor, search_range=None):
    left, right = [read_image(folder / f"im{i}.png") for i in (0, 1)]
    gt_path = folder / "disp0.pfm"
    gt = read_pfm(gt_path if gt_path.exists() else folder / "disp0GT.pfm")
    h, w = gt.shape
    if left.shape != right.shape or left.shape[:2] != gt.shape:
        raise ValueError("Görüntüler ve GT aynı boyutta olmalı.")
    cfg = dict(line.strip().split("=", 1) for line in
               (folder / "calib.txt").read_text().splitlines() if "=" in line)
    # Sol kameranın kalibrasyonundan odak uzaklıklarını ve optik merkezi çıkar.
    k = np.fromstring(cfg["cam0"].strip("[]").replace(";", " "), sep=" ").reshape(3, 3)
    size = (max(1, round(w * factor)), max(1, round(h * factor)))
    sx, sy = size[0] / w, size[1] / h
    images = [cv2.resize(im, size, interpolation=cv2.INTER_AREA) for im in (left, right)]
    # Disparite yatay piksel birimindedir. GT örneklemesinde geçersiz değerler karıştırılmaz.
    gt = cv2.resize(gt, size, interpolation=cv2.INTER_NEAREST_EXACT) * sx
    # Görüntü yeniden örneklendiği için odak uzaklığı ve optik merkezi yeni piksel ızgarasına taşı.
    cal = (k[0, 0]*sx, k[1, 1]*sy, (k[0, 2]+0.5)*sx-0.5,
           (k[1, 2]+0.5)*sy-0.5, float(cfg["baseline"]), float(cfg["doffs"])*sx)
    return *images, gt, cal, 16 * int(np.ceil(float(search_range or cfg["ndisp"])*sx / 16))


def cloud(path, disparity, color, cal):
    fx, fy, cx, cy, baseline, offset = cal
    valid = np.isfinite(disparity) & (disparity + offset > 0)
    y, x = np.where(valid)
    # İki kamera arasındaki mesafe ve yatay kaymadan her pikselin derinliğini hesapla.
    z = fx * baseline / (disparity[y, x] + offset)
    xyz = np.column_stack(((x-cx)*z/fx, (y-cy)*z/fy, z))
    header = ("ply\nformat binary_little_endian 1.0\ncomment units mm\n"
              f"element vertex {len(x)}\nproperty float x\nproperty float y\nproperty float z\n"
              "property uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n")
    points = np.empty(len(x), dtype=[("xyz", "<f4", 3), ("rgb", "u1", 3)])
    # OpenCV renkleri BGR sırasıyla okur. PLY dosyası için kırmızı ve maviyi yer değiştir.
    points["xyz"], points["rgb"] = xyz, color[y, x, ::-1]
    with path.open("wb") as f:
        f.write(header.encode("ascii"))
        points.tofile(f)
