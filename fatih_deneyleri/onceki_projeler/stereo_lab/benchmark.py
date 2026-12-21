"""Gerçek stereo çiftlerinde kontrollü bozulma ve eşleştirme deneyi.

Örnek: python benchmark.py --data ../veriler --scenes-per-dataset 3 --out results.csv
Sahne sınırı verilmezse üç veri klasöründeki tüm etiketli çiftler işlenir.
"""
import argparse
import csv
import hashlib
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter

import cv2
import numpy as np

from data_io import load_scene
from methods import METHODS, predict


# Ölçek, referans haritası ve kamera parametrelerine de uygulanır. ETH3D'nin
# bazı kalibrasyon dosyalarında arama üst sınırı tüm görüntü genişliğidir.
# Önceki deneyde olduğu gibi tam çözünürlükte 128 piksel ile sınırlarız.
DATASETS = {
    "Middlebury2014": ("data", 0.25, None),
    "ETH3D": ("eth3d", 0.5, 128),
    "KITTI2015": ("kitti", 0.5, 192),
}
CASES = ("clean", "noise", "blur", "low_contrast", "mixed")
COLUMNS = (
    "dataset", "scene", "scale", "num_disparities", "case", "views", "seed",
    "method", "region", "n_gt", "n_valid", "mae_px", "rmse_px", "bad2_pct",
    "coverage_pct", "seconds",
)


def region_of_interest(shape, right=False):
    """Sağdaki kaydırılmış dikdörtgen sol alanı kısmen örter."""
    height, width = shape[:2]
    if right:
        return np.s_[height // 5:3 * height // 5, width // 2:4 * width // 5]
    return np.s_[height // 4:3 * height // 4, width // 3:2 * width // 3]


def degrade(image, case, roi, seed):
    """Bozulma kaynağını tam görüntüden hesaplar, yalnız hedef alana yazar."""
    if case == "clean":
        return image
    # Tüm resme uygulanan bulanıklık, dikdörtgenin kenarını filtrelerken
    # komşu piksellerin gerçekten görüntüdeki değerlerini kullanır.
    source = image
    if case in ("blur", "mixed"):
        sigma = 2.5 if case == "blur" else 1.5
        source = cv2.GaussianBlur(image, (0, 0), sigma)
    patch = source[roi].astype(np.float32)
    if case in ("low_contrast", "mixed"):
        # 128 gri seviyesinin iki yanındaki farkları daraltır. Ortalamayı
        # çıkartmak yerine sabit merkez seçmek deneyi yeniden üretilebilir kılar.
        patch = 128 + 0.35 * (patch - 128)
    if case in ("noise", "mixed"):
        sigma = 35 if case == "noise" else 15
        rng = np.random.default_rng(seed)
        patch += rng.normal(0, sigma, patch.shape).astype(np.float32)
    result = image.copy()
    result[roi] = np.clip(np.rint(patch), 0, 255).astype(np.uint8)
    return result


def scores(disparity, gt, labeled):
    """Pozitif sonsuzluk/NaN gibi geçersiz GT değerleri önceden elenmiştir."""
    n_gt = np.count_nonzero(labeled)
    # Paydada referansı bulunan pikseller, mutlak hata hesabında ayrıca tahmini bulunanlar yer alır.
    valid = labeled & np.isfinite(disparity) & (disparity >= 0)
    n_valid = np.count_nonzero(valid)
    error = disparity[valid].astype(np.float64) - gt[valid]
    # MAE ve RMSE yalnız tahmini olan pikseller içindir. Bad-2 ayrıca tahminsiz
    # pikselleri cezalandırır. Böylece haritaya daha çok delik açarak sonuç
    # iyileşmiş gibi gösterilemez. Eşik, çalışma çözünürlüğündeki 2 pikseldir.
    bad = n_gt - n_valid + np.count_nonzero(np.abs(error) > 2)
    return dict(n_gt=n_gt, n_valid=n_valid,
                mae_px=np.mean(np.abs(error)) if n_valid else np.nan,
                rmse_px=np.sqrt(np.mean(error ** 2)) if n_valid else np.nan,
                bad2_pct=100 * bad / n_gt if n_gt else np.nan,
                coverage_pct=100 * n_valid / n_gt if n_gt else np.nan)


def run_scene(args, writer, dataset, folder, scale, search):
    left, right, gt, _, count = load_scene(folder, scale, search)
    labeled = np.isfinite(gt) & (gt >= 0)
    roi = region_of_interest(left.shape)
    roi_mask = np.zeros_like(labeled)
    roi_mask[roi] = True
    # Python'un hash() değeri bir sonraki oturumda değişebilir. Bu nedenle
    # sahneye özgü, kararlı bir sayı üretiriz. Sağ ve sol gürültüler bağımsızdır.
    digest = hashlib.sha256(f"{dataset}/{folder.name}".encode()).digest()
    seed = args.seed + int.from_bytes(digest[:4], "little")
    for case in args.cases:
        left_input = degrade(left, case, roi, seed)
        # Temiz koşulda iki görüntü de aynen kullanılır; yinelenen ölçüm yoktur.
        for views in (("left",) if case == "clean" else args.views):
            right_input = right
            if views == "both":
                right_input = degrade(right, case, region_of_interest(right.shape, True), seed + 1)
            for method in args.methods:
                # Süreyi yalnız tahmin çağrısı için ölç. Görüntü okuma ve metrik hesabı hariçtir.
                start = perf_counter()
                disp = predict(left_input, right_input, count, method)
                elapsed = perf_counter() - start
                if disp.shape != gt.shape:
                    raise ValueError(f"{method}: tahmin ve GT şekilleri farklı")
                info = dict(dataset=dataset, scene=folder.name, scale=scale, num_disparities=count,
                            case=case, views=views, seed=args.seed, method=method,
                            seconds=round(elapsed, 6))
                # Tahmin fonksiyonu maske ve GT almaz. 'left_roi', sabit sol
                # dikdörtgendir. Temiz koşulda aynı alan kontrol olarak ölçülür.
                for name, region in (("all", labeled), ("left_roi", labeled & roi_mask)):
                    writer.writerow({**info, "region": name, **scores(disp, gt, region)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=Path("results/benchmark.csv"))
    parser.add_argument("--datasets", nargs="+", choices=list(DATASETS), default=list(DATASETS))
    parser.add_argument("--methods", nargs="+", choices=list(METHODS), default=list(METHODS))
    parser.add_argument("--cases", nargs="+", choices=CASES, default=list(CASES))
    parser.add_argument("--views", nargs="+", choices=["left", "both"], default=["left", "both"])
    parser.add_argument("--scenes-per-dataset", type=int)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.seed < 0 or (args.scenes_per_dataset is not None and args.scenes_per_dataset < 1):
        parser.error("Tohum sıfır veya pozitif, sahne sayısı en az 1 olmalı.")
    cv2.setNumThreads(1)
    jobs = []
    for dataset in args.datasets:
        subfolder, scale, search = DATASETS[dataset]
        scenes = sorted(p.parent for p in (args.data / subfolder).glob("*/calib.txt"))
        if not scenes:
            parser.error(f"Kalibrasyon ve sahne dosyaları bulunamadı: {args.data / subfolder}")
        if args.scenes_per_dataset and len(scenes) > args.scenes_per_dataset:
            # İlk N kare benzer olabilir. Alfabetik listenin iki ucunu kapsayan
            # eşit aralıklı indeksler seçilir. Seçimde GT veya skor kullanılmaz.
            indices = np.linspace(0, len(scenes) - 1, args.scenes_per_dataset, dtype=int)
            scenes = [scenes[i] for i in indices]
        jobs.extend((dataset, folder, scale, search) for folder in scenes)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    # Deney yarıda kesilirse önceki tamamlanmış CSV bozulmaz. İşlem ancak bütün
    # satırlar başarıyla yazıldıktan sonra çıktıyı tek adımda değiştirir.
    tmp = NamedTemporaryFile(dir=args.out.parent, prefix=args.out.stem, suffix=".tmp",
                             mode="w", newline="", encoding="utf-8-sig", delete=False)
    try:
        with tmp:
            writer = csv.DictWriter(tmp, fieldnames=COLUMNS)
            writer.writeheader()
            for index, (dataset, folder, scale, search) in enumerate(jobs, start=1):
                print(f"[{index}/{len(jobs)}] {dataset} / {folder.name}", flush=True)
                run_scene(args, writer, dataset, folder, scale, search)
                tmp.flush()
        os.replace(tmp.name, args.out)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    print(f"CSV: {args.out.resolve()}")


if __name__ == "__main__":
    main()
