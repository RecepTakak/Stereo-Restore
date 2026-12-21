"""Bulanıklık seçimini ve fotometrik düzeltmeyi bilinen müdahalelerle ölçer.

    python -m fatih_deneyleri.onarim_tanisi --per-dataset 2 --max-width 384

Sonuçlar yöntem başarısının bağımsız nihai testi değil, seçilen sahnelerde teşhistir.
"""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from .stereo_data import DEFAULT_DATA, THRESHOLDS, load_scene, sampled_scenes
from .stereo_methods import StereoExperiment


def bad_rate(pred, pair, threshold, region=None):
    """Tahmin çalışma pikselinde, etiket ve eşik girdi dosyasının pikselinde."""
    mask = np.isfinite(pair.truth) & (pair.truth > 0) & (pair.truth < 5000)
    if region is not None:
        mask &= region
    residual = np.abs(pred[mask] / pair.scale - pair.truth[mask])
    return 100 * (~(residual <= threshold)).mean() if residual.size else np.nan


def blur_rows(pair, threshold):
    """Pozitif sigma seçimini bilinen sol bölgeye göre içeride/dışarıda say."""
    h, w = pair.left.shape[:2]
    inside = np.zeros((h, w), dtype=bool)
    inside[h // 4:3 * h // 4, w // 3:3 * w // 4] = True
    for injected in (0.0, 0.8, 1.5, 2.5):
        left = pair.left.copy()
        if injected:
            left[inside] = cv2.GaussianBlur(left, (0, 0), injected)[inside]
        experiment = StereoExperiment(left, pair.right, pair.count)
        sigma_left, sigma_right = experiment.blur_estimates()
        detected = sigma_left > 0
        positive = inside & detected
        # Koşullu ortalama seçilmemiş alanları dışlar. Yanında tüm bölgenin
        # mutlak sapmasını da veriyoruz; seçilmeyen piksel sıfır olarak kalır.
        yield dict(injected_sigma_work_px=injected, roi_pixels=int(inside.sum()),
                   flagged_inside_pct=100 * detected[inside].mean(),
                   flagged_outside_pct=100 * detected[~inside].mean(),
                   flagged_donor_pct=100 * (sigma_right > 0).mean(),
                   selected_sigma_roi=sigma_left[positive].mean() if positive.any() else np.nan,
                   selected_exact_sigma_roi_pct=100*(sigma_left[positive] == injected).mean()
                   if positive.any() and injected else np.nan,
                   all_pixel_sigma_roi_mae=np.abs(sigma_left[inside] - injected).mean(),
                   roi_bad_raw=bad_rate(experiment.predict("raw"), pair, threshold, inside),
                   roi_bad_after=bad_rate(experiment.predict("blur_transfer"), pair, threshold, inside))


def withheld_warp(pair):
    """Sol GT ile sağa izdüşüm; dışarıdaki ve çakışmada arkada kalan pikseller elenir."""
    truth = pair.truth
    h, w = truth.shape
    yy, xx = np.indices((h, w), dtype=np.int32)
    d = np.where(np.isfinite(truth) & (truth > 0) & (truth < 5000), truth * pair.scale, 0)
    xr = xx - d
    ix = np.rint(xr).astype(np.int32).clip(0, w-1)
    valid = (d > 0) & (xr >= 0) & (xr < w - 1)
    # Aynı sağ piksele yönelen en yakın yüzey (d büyük) önceliklidir.
    front = np.full((h, w), -np.inf, np.float32)
    np.maximum.at(front, (yy[valid], ix[valid]), d[valid])
    visible = valid & (d >= front[yy, ix] - 0.5)
    # Çeyrek blok yalnız dış değerlendirmeye ayrılır. Parametre uyumu ve
    # yöntemin iç kabul testi, kalan bloklardaki tahmini eşleşmeleri kullanır.
    held = (xx // 32 + yy // 32) % 4 == 0
    return xr.astype(np.float32), yy.astype(np.float32), held, visible


def exposure_rows(pair, threshold):
    """Bilinen α, β sağ kameraya eklenir. Kalan doğal farklar ayrıca ölçülür."""
    left, right = (cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) for im in (pair.left, pair.right))
    xr, yy, held, visible = withheld_warp(pair)
    byte_axis = np.arange(256)
    for gain, bias in ((1.0, 0), (0.65, 10), (1.35, -12)):
        lut = np.clip(np.rint(gain * byte_axis + bias), 0, 255).astype(np.uint8)
        damaged = cv2.LUT(right, lut)
        trial = StereoExperiment(left, damaged, pair.count)
        repaired, info, prediction = trial.exposure_audit(~held)

        def warp(image):
            return cv2.remap(image.astype(np.float32), xr, yy, cv2.INTER_LINEAR)

        raw_donor, repaired_donor, clean_donor = map(warp, (damaged, repaired, right))
        # Her iki ölçüm aynı doygun olmayan pikselleri kullanır; destek
        # maskesinin hesabına onarım sonucu girmez.
        support = (visible & held & (left > 4) & (left < 251) &
                   (raw_donor > 4) & (raw_donor < 251) & (clean_donor > 4) & (clean_donor < 251))

        def median_absolute(a, b):
            return np.median(np.abs(a[support] - b[support])) if support.any() else np.nan

        yield dict(right_injected_gain=gain, right_injected_offset=bias,
                   ideal_inverse_gain=1 / gain, ideal_inverse_offset=-bias / gain,
                   estimated_gain=info["exposure_gain"], estimated_offset=info["exposure_offset"],
                   accepted=int(info["exposure_accepted"]), candidate_fit_check_pixels=info["exposure_samples"],
                   holdout_gt_pixels=int(support.sum()),
                   gt_warp_median_before=median_absolute(raw_donor, left),
                   gt_warp_median_after=median_absolute(repaired_donor, left),
                   clean_right_median_before=median_absolute(raw_donor, clean_donor),
                   clean_right_median_after=median_absolute(repaired_donor, clean_donor),
                   bad_raw=bad_rate(trial.predict("raw"), pair, threshold),
                   bad_after=bad_rate(prediction, pair, threshold))


def write_csv(path, rows):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA, help="Veri kökü; STEREO_DATA_DIR ayarını geçersiz kılar")
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "results")
    parser.add_argument("--per-dataset", type=int, default=2)
    parser.add_argument("--max-width", type=int, default=384)
    parser.add_argument("--seed", type=int, default=19631)
    args = parser.parse_args()
    if args.per_dataset < 1 or args.max_width < 32:
        parser.error("Sahne sayısı pozitif, genişlik en az 32 olmalı.")
    cv2.setNumThreads(1)
    blur, exposure = [], []
    for ds, threshold in THRESHOLDS.items():
        for scene in sampled_scenes(args.data, ds, args.per_dataset, args.seed):
            pair = load_scene(args.data, ds, scene, args.max_width)
            key = dict(dataset=ds, scene=scene, scale=pair.scale, threshold_original_px=threshold)
            blur.extend({**key, **r} for r in blur_rows(pair, threshold))
            exposure.extend({**key, **r} for r in exposure_rows(pair, threshold))
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "onarim_tanisi_bulaniklik.csv", blur)
    write_csv(args.out / "onarim_tanisi_pozlama.csv", exposure)


if __name__ == "__main__":
    main()
