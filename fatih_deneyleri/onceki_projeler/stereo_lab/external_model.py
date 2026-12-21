"""Aynı deney girdisini dış modele ver ve dışarıdan gelen sol dispariteyi puanla."""
import argparse
import csv
from pathlib import Path
import hashlib
import cv2
import numpy as np
from benchmark import CASES, DATASETS, degrade, region_of_interest, scores
from data_io import load_scene


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--dataset", choices=DATASETS, required=True)
    p.add_argument("--scene", required=True)
    p.add_argument("--case", choices=CASES, default="blur")
    p.add_argument("--views", choices=["left", "both"], default="left")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", type=Path, default=Path("external"))
    p.add_argument("--prediction", type=Path, help="Hizalanmış sol harita, H×W, piksel biriminde NPY")
    p.add_argument("--model", default="external_model")
    args = p.parse_args()
    folder, scale, search = DATASETS[args.dataset]
    left, right, gt, _, _ = load_scene(args.data/folder/args.scene, scale, search)
    dest = args.out/args.dataset/args.scene/f"{args.case}_{args.views}_{args.seed}"
    dest.mkdir(parents=True, exist_ok=True)
    roi = region_of_interest(left.shape)
    if args.prediction is None:
        # Aynı sahne, koşul ve tohum için benchmark.py ile birebir aynı gürültüyü üret.
        key = hashlib.sha256(f"{args.dataset}/{args.scene}".encode()).digest()
        seed = args.seed + int.from_bytes(key[:4], "little")
        left = degrade(left, args.case, roi, seed)
        if args.views == "both":
            right = degrade(right, args.case, region_of_interest(right.shape, True), seed+1)
        for name, image in [("left", left), ("right", right)]:
            ok, encoded = cv2.imencode(".png", image)
            if not ok:
                raise OSError("PNG kodlama başarısız.")
            encoded.tofile(dest/f"{name}.png")
        print(dest)
        return
    # Ağın iç yeniden boyutlandırması ya da pad işlemi varsa, önce çıktıyı
    # sol girdi koordinatlarına geri getirin. Renkli görsel/derinlik, piksel
    # biriminde dispariteyle aynı ölçümü vermez. Boyut uyuşmazlığı reddedilir.
    disp = np.load(args.prediction, allow_pickle=False)
    if disp.shape != gt.shape or not np.issubdtype(disp.dtype, np.floating):
        p.error("Beklenen çıktı kayan noktalı H×W harita, şekil: "+str(gt.shape))
    valid = np.isfinite(gt) & (gt >= 0)
    local = np.zeros_like(valid)
    local[roi] = True
    entries = []
    # Dış modelin başarısını hem tüm etiketli piksellerde hem de sol deney bölgesinde ölç.
    for name, mask in [("all", valid), ("left_roi", valid & local)]:
        entries.append(dict(dataset=args.dataset, scene=args.scene, case=args.case,
                            views=args.views, seed=args.seed, method=args.model, region=name,
                            **scores(disp, gt, mask)))
    with (dest/f"{args.model}_metrics.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=entries[0])
        writer.writeheader()
        writer.writerows(entries)
    print(entries[0])


if __name__ == "__main__":
    main()
