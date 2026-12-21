"""Middlebury'de üç SGBM ayarını karşılaştırır, seçimi kilitleyip KITTI'de sınar."""
import argparse
import csv
import hashlib
from pathlib import Path
from statistics import mean
import cv2
import numpy as np
from benchmark import CASES, DATASETS, degrade, region_of_interest, scores
from data_io import load_scene
from methods import _disparity, _gray

# Üç adayın yalnız blok boyutu ve ona bağlı düzgünlük cezaları değişir.
# Büyük blok düz yüzeyde daha çok kanıt toplar, ince kenarları yayabilir.
BLOCKS = (5, 3, 7)


def measure(root, ds, blocks):
    folder, scale, search = DATASETS[ds]
    result = []
    scenes = sorted((root/folder).glob("*/calib.txt"))
    if not scenes:
        raise ValueError(f"Veri bulunamadı: {root/folder}")
    for path in scenes:
        left, right, gt, _, count = load_scene(path.parent, scale, search)
        roi = region_of_interest(left.shape)
        seed = 42 + int.from_bytes(hashlib.sha256(f"{ds}/{path.parent.name}".encode()).digest()[:4], "little")
        for case in CASES:
            # Üç blok boyutunu aynı bozulmuş sol görüntü ve aynı temiz sağ görüntüyle sına.
            a, b = _gray(degrade(left, case, roi, seed)), _gray(right)
            for block in blocks:
                mat = cv2.StereoSGBM_create(minDisparity=0, numDisparities=count,
                    blockSize=block, P1=8*block**2, P2=32*block**2, uniquenessRatio=8,
                    speckleWindowSize=50, speckleRange=2, disp12MaxDiff=1,
                    preFilterCap=31, mode=cv2.STEREO_SGBM_MODE_SGBM_3WAY)
                d = _disparity(mat,a,b)
                result.append(dict(dataset=ds, scene=path.parent.name, case=case,
                    block=block, **scores(d,gt,np.isfinite(gt) & (gt>=0))))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=Path("results/tuning.csv"))
    args = parser.parse_args()
    cv2.setNumThreads(1)
    dev = measure(args.data, "Middlebury2014", BLOCKS)
    # Her aday için geliştirme sahneleri ve koşulları üzerindeki ortalama Bad-2 değerini hesapla.
    best = min(BLOCKS, key=lambda b: mean(r["bad2_pct"] for r in dev if r["block"]==b))
    # Ayrı veri ailesindeki referanslara ayar seçimi tamamlandıktan sonra bakılır.
    test = measure(args.data,"KITTI2015",sorted({5,best}))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w",newline="",encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=[*dev[0],"partition","chosen_block"])
        writer.writeheader()
        for partition, entries in [("development", dev), ("external_test", test)]:
            for row in entries:
                writer.writerow({**row,"partition":partition,"chosen_block":best})
    print(f"Middlebury üzerinde seçilen blok: {best}. Sonuçlar: {args.out}")


if __name__ == "__main__":
    main()
