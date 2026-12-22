"""MGSR'yi paketlenmiş altı stereo çift üzerinde çalıştırıp çevrimdışı sunum üretir."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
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
# Depoda karsilastirma, fatih_deneyleri içindedir; final düzeninde yan yanadır. İkisi de çalışır.
sys.path[:0] = [str(HERE.parent), str(HERE.parent.parent)]
from fatih_deneyleri.stereo_data import read_image
from karsilastirma.referans_arsivi import COMMIT, DESTINATION, verify_archive
from karsilastirma.run_recep import frozen_modules


@dataclass(frozen=True)
class Example:
    folder: str
    dataset: str
    scene: str
    title: str
    condition: str
    focus: str
    center: tuple[float, float]  # Sol görüntüde yakın planın merkezi, boyuta oranla.
    real: bool = False           # Hasar gerçek mi, yoksa sonradan mı eklendi?
    ndisp: int = 128


EXAMPLES = (
    Example("00_yagmurlu_yol", "DrivingStereo", "rainy road, 2018-08-17-10-29-10-228", "Rain and haze",
            "A car in real rain. The left view is hazy. The right view is clear.",
            "Zoom in on the trees and the road edge. Then open Distance maps to see the road come back.",
            (0.78, 0.50), real=True),
    Example("04_karanlik_aydinlik", "Middlebury 2006", "Rocks2", "Dark and bright",
            "The left photo is dark. The right photo is bright and has different light.",
            "MGSR makes the left photo agree with the right photo. It does not change the right photo.",
            (0.45, 0.40), real=True, ndisp=256),
    Example("05_odak_disi", "ETH3D", "electro_2l", "Out of focus",
            "We made the left photo blurry. The right photo is sharp.",
            "Zoom in to see the fine lines come back.", (0.50, 0.50)),
    Example("06_yagmur_cizgileri", "ETH3D", "playground_1s", "Rain streaks",
            "We added different rain streaks to both photos.",
            "A streak is in one photo only. The building is in both. MGSR keeps what both photos agree on.",
            (0.40, 0.60)),
    Example("07_dusuk_isik_gurultusu", "ETH3D", "delivery_area_2l", "Noise",
            "We added strong noise to both photos, as in low light.",
            "Zoom in on the van. The noise goes down and the shape stays.", (0.62, 0.45)),
    Example("08_iki_kamera_puslu", "DrivingStereo", "hazy road, 2018-10-25-08-18-12-014", "No help",
            "Haze in both photos. There is no clear photo to learn from.",
            "This is a limit. MGSR finds no repair that it can trust, so it changes nothing.",
            (0.45, 0.40), real=True),
)


def image_uri(image, *, photo=False):
    """Fotoğrafın gösterim kopyasını JPEG, hata sınıflarını kayıpsız PNG olarak göm."""
    if photo and image.shape[1] > 1280:
        image = cv2.resize(image, (1280, round(1280 * image.shape[0] / image.shape[1])), interpolation=cv2.INTER_AREA)
    ext, params = (".jpg", [cv2.IMWRITE_JPEG_QUALITY, 92]) if photo else (".png", [cv2.IMWRITE_PNG_COMPRESSION, 6])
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


def thicken(image, known):
    """Seyrek lazer etiketlerini yalnız gösterim için 3 x 3 piksele genişlet. Ölçümü değiştirmez."""
    if known.mean() > 0.3:
        return image
    grown = cv2.dilate(image, np.ones((3, 3), np.uint8))
    grown[known] = image[known]
    return grown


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
    return thicken(change, known), int(fixed.sum()), int(lost.sum())


def measure(example, frozen):
    """Etiketi sadece puanlama ve görselleştirme için kullan, MGSR'ye yalnız çifti ver."""
    directory = HERE / "ornekler" / example.folder
    pair = tuple(read_image(directory / name) for name in ("sol.png", "sag.png"))
    with np.load(directory / "referans.npz", allow_pickle=False) as archive:
        truth = archive["disparity"]

    h, w = pair[0].shape[:2]
    if pair[0].shape != pair[1].shape or truth.shape != (h, w):
        raise ValueError(f"{example.scene}: kamera ve etiket boyutları farklı.")
    # Sunumdaki ve depodaki renkli SGBM. Arama sınırı ve eşleyici iki ölçümde de aynıdır.
    calibration = {"width": w, "ndisp": example.ndisp}
    restored = frozen.auto_restore(*pair, calibration)
    engine = frozen.make_sgbm(calibration)
    before, after = (frozen.disparity_pixels(engine.compute(*views)) for views in (pair, restored))
    base_score, rest_score = (frozen.score(pred, truth) for pred in (before, after))
    changes, fixed, lost = error_transitions(before, after, truth)
    # Uç değerlerin renk dağılımını ezmemesi için yalnız gösterimi %99'da doyur.
    vmax = max(1, int(np.ceil(np.nanpercentile(truth, 99))))
    # Yakın plan iki kamerada aynı yeri göstersin: sağ merkez, oradaki disparite kadar kayar.
    x, y = round(example.center[0] * w), round(example.center[1] * h)
    near = truth[max(0, y - 25):y + 25, max(0, x - 25):x + 25]
    shift = float(np.nanmedian(near)) / w if np.isfinite(near).any() else 0.0
    return {
        "dataset": example.dataset, "scene": example.scene, "title": example.title, "real": example.real,
        "condition": example.condition, "focus": example.focus, "ndisp": example.ndisp,
        "centers": [example.center, (example.center[0] - shift, example.center[1])],
        "changed": [bool((old != new).any()) for old, new in zip(pair, restored)],
        "width": w, "height": h, "vmax": vmax, "raw": base_score, "restored": rest_score,
        "fixed": fixed, "lost": lost,
        "photos": [[image_uri(image, photo=True) for image in views] for views in (pair, restored)],
        "disparities": [image_uri(disparity_image(d, vmax)) for d in (before, after)] +
                       [image_uri(thicken(disparity_image(truth, vmax), np.isfinite(truth)))],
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
        # OpenCV hesap sırasında GIL'i bırakır. Üç iş parçacığı belleği sınırlı tutar ve süreyi kısaltır.
        with ThreadPoolExecutor(3) as pool:
            for i, case in enumerate(pool.map(lambda example: measure(example, frozen), EXAMPLES), start=1):
                print(f"[{i}/{len(EXAMPLES)}] {case['title']}: hata %{case['raw']['bad2']:.2f} -> %{case['restored']['bad2']:.2f}", flush=True)
                cases.append(case)
    save_page(path, cases)
    print(f"Sunum hazır: {path}")
    if not args.no_browser:
        webbrowser.open_new_tab(path.as_uri())


if __name__ == "__main__":
    main()

