"""MGSR'yi üç paketlenmiş ETH3D çifti üzerinde çalıştırıp çevrimdışı sunum üretir."""
import argparse
import base64
from dataclasses import dataclass
import json
import os
from pathlib import Path
import sys
import tempfile
import webbrowser
from zipfile import ZipFile

import cv2
import numpy as np


# Çalışma dizini değişse de hem demo verileri hem de proje modülleri bulunur.
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from fatih_deneyleri.stereo_data import read_image
from fatih_deneyleri.stereo_methods import StereoExperiment
from karsilastirma.referans_arsivi import COMMIT, DESTINATION, verify_archive
from karsilastirma.run_recep import frozen_modules


@dataclass(frozen=True)
class Example:
    folder: str
    scene: str
    title: str
    condition: str
    focus: str
    side: int     # Açılışta hangi kamera gösterilsin? Sol = 0, sağ = 1.
    center: tuple[float, float]  # Yakın planın merkezi, görüntü boyutuna oranla.


EXAMPLES = (
    Example("01_bulaniklik", "delivery_area_1l", "Blur in the left camera",
            "Gaussian blur (σ = 4 px) was added to the left image. The right image is clean.",
            "Zoom in on an edge, then switch to Disparity to see where SGBM recovered a match.",
            0, (0.53, 0.65)),
    Example("02_gurultu", "playground_1l", "Noise in the right camera",
            "Gaussian noise (σ = 30 intensity levels) was added to the right image. The left image is clean.",
            "Zoom in to see the noise. Switch to Disparity to see where gaps in the original estimate were filled.",
            1, (0.56, 0.55)),
    Example("03_odak_kaybi", "electro_1l", "Defocus in both cameras",
            "A disk-shaped blur with a radius of 6 px was applied to both images.",
            "Inspect the same edge in both cameras, then open Pixel changes to see where restoration helped and where it introduced errors.",
            0, (0.50, 0.56)),
)


def image_uri(image, *, photo=False):
    """Fotoğrafın gösterim kopyasını JPEG, hata sınıflarını kayıpsız PNG olarak göm."""
    ext, params = (".jpg", [cv2.IMWRITE_JPEG_QUALITY, 95]) if photo else (".png", [cv2.IMWRITE_PNG_COMPRESSION, 6])
    ok, encoded = cv2.imencode(ext, image, params)
    if not ok:
        raise OSError("Sunum görseli kodlanamadı.")
    mime = "jpeg" if photo else "png"
    return f"data:image/{mime};base64," + base64.b64encode(encoded).decode("ascii")


def disparity_image(disparity, vmax):
    """Önce, sonra ve referans için aynı renk ölçeğini kullan. Eksik tahmin siyahtır."""
    valid = np.isfinite(disparity)
    levels = np.zeros(disparity.shape, dtype=np.uint8)
    levels[valid] = np.rint(255 * np.clip(disparity[valid] / vmax, 0, 1)).astype(np.uint8)
    colored = cv2.applyColorMap(levels, cv2.COLORMAP_TURBO)
    colored[~valid] = 0
    return colored


def error_transitions(before, after, truth):
    """İki piksel eşiğinde, aynı etiketli piksellerin doğruluk durumu nasıl değişti?"""
    known = np.isfinite(truth)
    was_ok = np.isfinite(before) & (np.abs(before - truth) <= 2)
    now_ok = np.isfinite(after) & (np.abs(after - truth) <= 2)
    fixed = known & ~was_ok & now_ok
    lost = known & was_ok & ~now_ok
    # OpenCV renkleri BGR sırasındadır. HTML lejandı aynı renklerin RGB karşılığını verir.
    change = np.zeros((*truth.shape, 3), dtype=np.uint8)
    change[known] = (64, 55, 50)
    change[known & was_ok & now_ok] = (199, 198, 184)
    change[fixed] = (216, 177, 56)
    change[lost] = (54, 116, 240)
    return change, int(fixed.sum()), int(lost.sum())


def measure(example, frozen):
    """Etiketi sadece puanlama ve görselleştirme için kullan, MGSR'ye yalnız çifti ver."""
    directory = HERE / "ornekler" / example.folder
    pair = tuple(read_image(directory / name) for name in ("sol.png", "sag.png"))
    with np.load(directory / "referans.npz", allow_pickle=False) as archive:
        truth = archive["disparity"]

    h, w = pair[0].shape[:2]
    if pair[0].shape != pair[1].shape or truth.shape != (h, w):
        raise ValueError(f"{example.scene}: kamera ve etiket boyutları farklı.")
    # ETH3D için ortak deneydeki 128 px arama sınırı her iki ölçümde de sabittir.
    calibration = {"width": w, "ndisp": 128}
    restored = frozen.auto_restore(*pair, calibration)
    before = StereoExperiment(*pair, 128).predict("raw")
    after = StereoExperiment(*restored, 128).predict("raw")
    base_score, rest_score = (frozen.score(pred, truth) for pred in (before, after))
    changes, fixed, lost = error_transitions(before, after, truth)
    # Uç değerlerin renk dağılımını ezmemesi için yalnız gösterimi %99'da doyur.
    vmax = max(1, int(np.ceil(np.nanpercentile(truth, 99))))
    return {
        "scene": example.scene, "title": example.title, "condition": example.condition,
        "focus": example.focus, "side": example.side, "center": example.center,
        "width": w, "height": h, "vmax": vmax, "raw": base_score, "restored": rest_score,
        "fixed": fixed, "lost": lost,
        "photos": [[image_uri(image, photo=True) for image in view] for view in zip(pair, restored)],
        "disparities": [image_uri(disparity_image(d, vmax)) for d in (before, after, truth)],
        "changes": image_uri(changes),
    }


def save_page(path, cases):
    """Başarılı koşuyu tek dosya olarak yayımla. Yarım çıktı önceki sunumun üzerine yazılmaz."""
    payload = {"examples": cases, "opencv": cv2.__version__, "numpy": np.__version__, "commit": COMMIT}
    template = (HERE / "sayfa.html").read_text(encoding="utf-8-sig")
    if template.count("__MGSR_DATA__") != 1:
        raise ValueError("Sunum şablonunda tek bir veri alanı olmalı.")
    page = template.replace("__MGSR_DATA__", json.dumps(payload, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(page)
        except OSError:
            stream.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true", help="HTML üret, tarayıcı açma.")
    parser.add_argument("--output", type=Path, default=HERE / "MGSR_Demo.html", help="Çıktı HTML dosyası.")
    args = parser.parse_args()
    path = args.output.expanduser().resolve()
    if path.suffix.lower() != ".html" or path == (HERE / "sayfa.html").resolve():
        parser.error("Çıktı, sayfa.html şablonundan farklı bir .html dosyası olmalı.")

    # Önce arşivin içeriğini sabit sürümle doğrula, ardından özgün kaynakları geçici olarak yükle.
    verify_archive(DESTINATION)
    cv2.setNumThreads(1)
    cases = []
    with ZipFile(DESTINATION) as archive, frozen_modules(archive) as (frozen, _, _):
        for i, example in enumerate(EXAMPLES, start=1):
            print(f"[{i}/{len(EXAMPLES)}] {example.scene} hesaplanıyor...", flush=True)
            case = measure(example, frozen)
            print(f"    Bad-2: %{case['raw']['bad2']:.2f} -> %{case['restored']['bad2']:.2f}", flush=True)
            cases.append(case)
    save_page(path, cases)
    print(f"Sunum hazır: {path}")
    if not args.no_browser:
        webbrowser.open_new_tab(path.as_uri())


if __name__ == "__main__":
    main()

