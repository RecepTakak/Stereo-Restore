"""Yayınlardaki etiketli stereo çiftlerinde proje yöntemlerini aynı piksellerde ölç."""
import argparse
import csv
import hashlib
import json
import os
import statistics
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from ders_deneyi import predictions
from methods import METHODS, predict
from paper_data import list_scenes, load_pair


THRESHOLDS = {"eth3d": 1, "middlebury2014": 2, "middlebury2021": 2,
              "kitti2012": 3, "kitti2015": 3}
COURSE = ("yerel_normalizasyon", "sol_ayrinti", "sag_ayrinti", "sag_ayrinti_opening")
ALL_METHODS = METHODS + COURSE


def measurements(disp, gt, threshold):
    # Etiketi bulunmayan pikseller tahmin başarılı olsa bile paydaya girmez.
    valid = np.isfinite(gt) & (gt > 0) & (gt < 5000)
    labels = gt[valid]
    pred = disp[valid]
    if not labels.size:
        raise ValueError("Sahnede ölçülebilir referans piksel yok.")
    # Eşleşme üretemeyen algoritma bu pikselleri atarak puanını yükseltemez.
    finite = np.isfinite(pred)
    error = np.abs(pred[finite] - labels[finite])
    missing = int(labels.size - error.size)
    return dict(n_gt=int(labels.size), n_pred=int(error.size),
                n_bad_gt=missing + int((error > threshold).sum()),
                n_bad_ge=missing + int((error >= threshold).sum()),
                n_d1=missing + int(((error > 3) & (error > .05 * labels[finite])).sum()),
                sum_abs_error=float(error.sum(dtype=np.float64)))


def evaluate(job):
    root, dataset, scene, names, cache = job
    file = cache / (scene + ".json")
    # Tamamlanmış sahneleri tekrar çalıştırmadan aynı deney kaldığı yerden sürebilir.
    if file.exists():
        return json.loads(file.read_text(encoding="utf-8"))
    cv2.setNumThreads(1)
    left, right, gt, count = load_pair(root, dataset, scene)
    if left.shape != right.shape or left.shape[:2] != gt.shape:
        raise ValueError(f"{scene}: görüntü ve etiket boyutları uyuşmuyor")
    noc = None
    if dataset == "middlebury2014":
        # Resmî görünürlük maskesinde 255, iki kamerada da görülen pikselleri belirtir.
        from paper_data import load_noc_mask
        noc = load_noc_mask(root, scene)
        if noc.shape != gt.shape or noc.dtype != np.bool_:
            raise ValueError(f"{scene}: görünürlük maskesi etiketle uyumlu olmalı.")
    rows = []

    def record(name, d):
        rows.append(dict(dataset=dataset, scene=scene, method=name, height=gt.shape[0],
                         width=gt.shape[1], disparities=count, threshold_px=THRESHOLDS[dataset],
                         **measurements(d, gt, THRESHOLDS[dataset])))
        if noc is not None:
            # Aynı tahmini iki protokolde ölçmek için yalnız değerlendirme alanını sınırla.
            counts = measurements(d[noc], gt[noc], THRESHOLDS[dataset])
            rows[-1].update(n_noc_gt=counts["n_gt"], n_noc_pred=counts["n_pred"],
                            n_noc_bad=counts["n_bad_gt"])

    for name in names:
        if name in METHODS:
            record(name, predict(left, right, count, name))
    # Ders deneyindeki dört seçeneği aynı üreticiden alarak ortak ara hesapları paylaş.
    if any(name in COURSE for name in names):
        for name, disp, _ in predictions(left, right, count):
            if name in COURSE and name in names:
                record(name, disp)
    tmp = file.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(rows), encoding="utf-8")
    tmp.replace(file)
    return rows


def summarize(rows):
    # Makro ortalamada her stereo çifti bir oy alır. Piksel havuzunda büyük sahnelerin ağırlığı artar.
    def macro(key):
        return 100 * statistics.mean(r[key] / r["n_gt"] for r in rows)

    n_gt = sum(r["n_gt"] for r in rows)
    n_pred = sum(r["n_pred"] for r in rows)
    summary = dict(pairs=len(rows), bad_gt_macro_pct=macro("n_bad_gt"), bad_ge_macro_pct=macro("n_bad_ge"),
                bad_gt_pooled_pct=100*sum(r["n_bad_gt"] for r in rows)/n_gt,
                d1_macro_pct=macro("n_d1"), d1_pooled_pct=100*sum(r["n_d1"] for r in rows)/n_gt,
                coverage_macro_pct=macro("n_pred"),
                mae_predicted_pooled_px=sum(r["sum_abs_error"] for r in rows)/n_pred if n_pred else "")
    if "n_noc_gt" in rows[0]:
        # Örtülmeyen piksel sayısı her sahnede farklı olabilir. İki ağırlığı ayrı kaydet.
        summary["noc_bad2_macro_pct"] = 100 * statistics.mean(r["n_noc_bad"] / r["n_noc_gt"] for r in rows)
        summary["noc_bad2_pooled_pct"] = 100 * sum(r["n_noc_bad"] for r in rows) / sum(r["n_noc_gt"] for r in rows)
        summary["noc_coverage_macro_pct"] = 100 * statistics.mean(r["n_noc_pred"] / r["n_noc_gt"] for r in rows)
    return summary


def write_csv(path, rows):
    # Geçici dosya tamamlandığında eskisinin üzerine taşınır. Yarım kalan çıktı kullanılmaz.
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True, choices=THRESHOLDS)
    parser.add_argument("--data", type=Path, default=Path("datasets"))
    parser.add_argument("--out", type=Path, default=Path("results/paper"))
    parser.add_argument("--methods", nargs="+", choices=ALL_METHODS, default=ALL_METHODS)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    if args.workers < 1 or len(args.methods) != len(set(args.methods)):
        parser.error("İşçi sayısı pozitif olmalı ve yöntemler tekrarlanmamalı.")
    scenes = list_scenes(args.data, args.dataset)
    # Kod veya kullanılan kütüphane değişirse eski tahminlerin yeni hesaplara karışmasını önle.
    sources = ("paper_benchmark.py", "paper_data.py", "methods.py", "matching.py", "ders_deneyi.py")
    digest = hashlib.sha256()
    for src in sources:
        digest.update(Path(__file__).with_name(src).read_bytes())
    digest.update(str((tuple(args.methods), cv2.__version__, np.__version__, args.data.resolve())).encode())
    cache = args.out / ".cache" / args.dataset / digest.hexdigest()[:16]
    cache.mkdir(parents=True, exist_ok=True)
    jobs = [(args.data, args.dataset, scene, args.methods, cache) for scene in scenes]
    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i, group in enumerate(pool.map(evaluate, jobs), start=1):
            rows.extend(group)
            if i % 10 == 0 or i == len(jobs):
                print(f"{args.dataset} {i}/{len(jobs)}", flush=True)
    summaries = []
    for method in args.methods:
        group = [r for r in rows if r["method"] == method]
        summaries.append(dict(dataset=args.dataset, split="all", method=method, **summarize(group)))
        if args.dataset == "kitti2015":
            # İlk proje çalışmasında görülen üç sahneyi çıkararak ek bir duyarlılık ölçümü yap.
            unseen = [r for r in group if r["scene"].split("_")[0] not in {"000000", "000080", "000160"}]
            if len(unseen) != len(group) - 3:
                raise ValueError("KITTI kimlikleri önceki deney kayıtlarıyla eşleşmedi.")
            summaries.append(dict(dataset=args.dataset, split="previously_unused", method=method,
                                  **summarize(unseen)))
    write_csv(args.out / f"{args.dataset}_pairs.csv", rows)
    write_csv(args.out / f"{args.dataset}_summary.csv", summaries)


if __name__ == "__main__":
    main()
