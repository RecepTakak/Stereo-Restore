"""Önceki 41 ortak vakayı kendi ızgarasında yeniden çalıştırıp eski skorlarla eşleştir."""
import argparse
import csv
import math
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np

from .ortak_test import array_id
from .run_recep import verify_archive, ARCHIVE, METRICS, evaluate_case, frozen_modules, local_cases, write_csv
from fatih_deneyleri.stereo_data import DEFAULT_DATA
from fatih_deneyleri.stereo_methods import method_names


ROOT = Path(__file__).resolve().parent
KEY = ("suite", "scene", "frame", "kind", "level", "views", "region", "matcher", "method")


def key(row):
    return tuple(row[name] for name in KEY)


def verify(data, previous):
    # Önceki sonuçları çift, bozulma, bölge, eşleştirici ve yöntemle bire bir eşle.
    with previous.open(encoding="utf-8-sig", newline="") as f:
        prior = list(csv.DictReader(f))
    recorded = {key(r): r for r in prior}
    if len(recorded) != len(prior):
        raise ValueError("Önceki sonuçta yinelenen satır var.")
    with ZipFile(ARCHIVE) as archive, frozen_modules(archive) as (common, middlebury, _):
        for suite, case in local_cases(middlebury, data):
            scene, frame, (kind, level, views), pair, truth, scale, cal = case[:7]
            valid = np.isfinite(truth)
            masks = {"all": valid}
            if len(case) == 8 and not case[7].all():
                masks.update(roi=valid & case[7], outside=valid & ~case[7])
            originals = [array_id(x) for x in (*pair, truth)]
            # Aynı iki görüntü her iki işlem hattına da verilir. Bölgesel maskeler
            # yalnız ölçüm içindir. Önceki sonuçtaki tüm yöntemler yeniden üretilir.
            rows = evaluate_case(suite, case, common, method_names(3))
            if originals != [array_id(x) for x in (*pair, truth)]:
                raise ValueError(f"Görüntü veya etiket değişti: {suite}/{scene}")
            for region, mask in masks.items():
                checked = 0
                for row in (r for r in rows if r["region"] == region):
                    old = recorded.pop(key(row))
                    if int(row["pixels"]) != int(mask.sum()):
                        raise ValueError("Puanlama maskesinin paydası değişti.")
                    for m in METRICS:
                        if row[m] == "" and old[m] == "":
                            continue
                        if not math.isclose(float(row[m]), float(old[m]), abs_tol=1e-7, rel_tol=0):
                            raise ValueError(f"Önceki çalıştırmadan farklı değer: {key(row)}, {m}")
                    checked += 1
                if not checked:
                    raise ValueError(f"Ölçüm yok: {suite}/{scene}/{region}")
                yield dict(suite=suite, scene=scene, frame=frame, kind=kind, level=level,
                           views=views, region=region, width=truth.shape[1], height=truth.shape[0],
                           scale=scale, ndisp=cal["ndisp"], left_sha256=originals[0],
                           right_sha256=originals[1], gt_sha256=originals[2], mask_sha256=array_id(mask),
                           gt_pixels=int(mask.sum()), verified_metric_rows=checked)
    if recorded:
        raise ValueError("Arşivde yeniden üretilemeyen önceki sonuç satırları var.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--previous", type=Path, default=ROOT/"results"/"recep_local_pairs.csv")
    parser.add_argument("--out", type=Path, default=ROOT/"results"/"ortak_test"/"onceki_41_manifest.csv")
    args = parser.parse_args()
    verify_archive(ARCHIVE)
    cv2.setNumThreads(1)
    rows = list(verify(args.data, args.previous))
    write_csv(args.out, rows)
    print(f"{sum(r['region']=='all' for r in rows)} çift/koşul, "
          f"{len(rows)} bölge, {sum(r['verified_metric_rows'] for r in rows)} skor satırı doğrulandı.")
