"""Kendi hizalanmış görüntü çiftinden ortak renk ölçeğinde disparite haritaları üret."""
import argparse
from pathlib import Path
import cv2
import numpy as np
from data_io import read_image
from methods import METHODS, predict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    parser.add_argument("--range-px", type=int, default=128,
                        help="Girdi çözünürlüğünde arama genişliği; 16'nın katı")
    parser.add_argument("--methods", nargs="+", choices=METHODS, default=list(METHODS))
    parser.add_argument("--out", type=Path, default=Path("pair_results"))
    args = parser.parse_args()
    left, right = read_image(args.left), read_image(args.right)
    args.out.mkdir(parents=True, exist_ok=True)
    for method in args.methods:
        disp = predict(left, right, args.range_px, method)
        # NPY fiziksel hesaplar için gerçek piksel kaymasını korur. PNG yalnız
        # görselleştirmedir; haritayı kontrastına göre ayrı ayrı ölçeklemek aynı
        # disparitenin iki yöntemde farklı renkte görünmesine neden olurdu.
        np.save(args.out / f"{method}.npy", disp)
        level = np.clip(np.nan_to_num(disp) * 255 / args.range_px, 0, 255).astype(np.uint8)
        rgb = cv2.applyColorMap(level, cv2.COLORMAP_TURBO)
        # Geçersiz tahminleri siyah göster. Sıfır kayması olan geçerli pikseller renk skalasında kalır.
        rgb[~np.isfinite(disp)] = 0
        ok, encoded = cv2.imencode(".png", rgb)
        if not ok:
            raise OSError("Disparite haritası PNG biçimine dönüştürülemedi.")
        encoded.tofile(args.out / f"{method}.png")


if __name__ == "__main__":
    main()
