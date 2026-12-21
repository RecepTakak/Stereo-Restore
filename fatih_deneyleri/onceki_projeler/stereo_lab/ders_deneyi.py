"""BSB663: Yerel kontrast, Sobel, frekans ayrımı ve ikili maske ile stereo deney."""
import argparse
import csv
import hashlib
from pathlib import Path

import cv2
import numpy as np
from benchmark import DATASETS, degrade, region_of_interest, scores
from data_io import load_scene
from matching import matchers
from methods import _gray, _disparity, _projection


def normalize_patch(image):
    # 9x9 çevrede ortalamayı kaldır, standart sapmaya böl. Düz yamalarda
    # küçük paydayla gürültüyü büyütmemek için en az 8 gri seviye kullan.
    a = image.astype(np.float32)
    mu = cv2.blur(a, (9, 9))
    sd = np.sqrt(np.maximum(cv2.blur(a*a, (9, 9)) - mu*mu, 0))
    return np.clip(128 + 32*(a-mu)/np.maximum(sd, 8), 0, 255).astype(np.uint8)


def edge_energy(image):
    # Tek piksel yerine bir yamanın ortalama gradyan büyüklüğünü ölç.
    dx = cv2.Sobel(image, cv2.CV_32F, 1, 0, ksize=3, scale=1/8)
    dy = cv2.Sobel(image, cv2.CV_32F, 0, 1, ksize=3, scale=1/8)
    return cv2.blur(cv2.magnitude(dx, dy), (7, 7))


def predictions(left, right, count):
    a, b = _gray(left), _gray(right)
    ml, mr = matchers(count)
    d = _disparity(ml, a, b)
    yield "sgbm", d, None
    yield "yerel_normalizasyon", _disparity(ml, normalize_patch(a), normalize_patch(b)), None
    # Koordinat ve güven yalnız ilk stereo gözleminden hesaplanır.
    y, xr, lr = _projection(d, _disparity(mr, b, a))
    ea, eb = edge_energy(a), edge_energy(b)[y, xr]
    # İki yönün de doğruladığı ve sağ yamada belirgin biçimde daha güçlü kenar bulunan pikselleri seç.
    mask = (lr & (eb > 5) & (ea < 0.65*eb)).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    # Açma (erozyon + genişleme), seçili pikseller arasındaki küçük adacıkları temizler.
    opened = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel) & mask
    af, bf = a.astype(np.float32), b.astype(np.float32)
    # Bulanık bileşeni çıkararak yalnız ince ayrıntıyı elde et. Sağ ayrıntıyı eşleşen sütundan al.
    own = af - cv2.GaussianBlur(af, (0, 0), 1.2)
    donor = (bf - cv2.GaussianBlur(bf, (0, 0), 1.2))[y, xr]
    # Aynı maske ve kazançta yalnız kullanılan ayrıntıyı değiştirerek
    # karşı kameranın katkısını ölç. İkinci karşılaştırmada yalnız maskeyi aç.
    for name, detail, keep in [("sol_ayrinti", own, mask), ("sag_ayrinti", donor, mask),
                               ("sag_ayrinti_opening", donor, opened)]:
        repaired = a.copy()
        idx = keep.astype(bool)
        repaired[idx] = np.clip(np.rint(af[idx] + 0.5*np.clip(detail[idx], -32, 32)), 0, 255)
        yield name, _disparity(ml, repaired, b), keep


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("datasets"))
    p.add_argument("--out", type=Path, default=Path("results/ders_deneyi.csv"))
    p.add_argument("--dataset", choices=DATASETS, nargs="+", default=list(DATASETS))
    p.add_argument("--scene", help="Örneğin Adirondack; ilgili veri kümesi ile kullanın.")
    args = p.parse_args()
    cv2.setNumThreads(1)
    rows = []
    for ds in args.dataset:
        root, scale, search = DATASETS[ds]
        files = sorted((args.data/root).glob("*/calib.txt"))
        if args.scene:
            files = [f for f in files if f.parent.name == args.scene]
        if not files:
            p.error(f"{ds}: sahne bulunamadı")
        for f in files:
            scene = f.parent.name
            l, r, gt, _, count = load_scene(f.parent, scale, search)
            roi = region_of_interest(gt.shape)
            labels = np.isfinite(gt) & (gt >= 0)
            local = np.zeros_like(labels)
            local[roi] = labels[roi]
            seed = 42 + int.from_bytes(hashlib.sha256(f"{ds}/{scene}".encode()).digest()[:4], "little")
            for case in ("clean", "blur", "low_contrast", "noise"):
                left = degrade(l, case, roi, seed)
                for method, disp, mask in predictions(left, r, count):
                    for region, valid in [("all", labels), ("left_roi", local)]:
                        rows.append(dict(dataset=ds, scene=scene, case=case, method=method,
                            region=region, updated_pixels=int(mask.sum()) if mask is not None else "",
                            **scores(disp, gt, valid)))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} ölçüm: {args.out.resolve()}")


if __name__ == "__main__":
    main()
