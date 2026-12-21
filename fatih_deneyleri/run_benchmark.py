"""Seçilmiş beş yöntemi gerçek stereo çiftlerinde aynı koşullarda değerlendirir.

Tam tarama: python -m fatih_deneyleri.run_benchmark --limit 0 --conditions clean blur contrast noise exposure mixed
Tüm adaylar: python -m fatih_deneyleri.run_benchmark --profile all --limit 5 --conditions clean blur
Aynı yöntem, sahne ve koşul için tek satır üretir (yerel durumlarda bölge başına).
"""
from argparse import ArgumentParser
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import json
import os
from pathlib import Path
from statistics import mean
from uuid import uuid4

import cv2
import numpy as np

from .stereo_data import CONDITIONS, DEFAULT_DATA, THRESHOLDS, load_scene, make_condition, sampled_scenes, scene_seed
from .stereo_methods import StereoExperiment, experiment_methods, predict_method


def score(prediction, truth, scope, cutoff):
    """Referans var ama tahmin yoksa Bad oranına hata olarak dahil et."""
    n = int(scope.sum())
    predicted = prediction[scope]
    known = np.isfinite(predicted)
    m = int(known.sum())
    errors = abs(predicted[known] - truth[scope][known])
    bad = (n - m) + int((errors > cutoff).sum())
    return dict(n_gt=n, n_pred=m, n_bad=bad, bad_pct=100*bad/n if n else None,
                coverage_pct=100*m/n if n else None,
                mae_valid_px=float(errors.mean(dtype=np.float64)) if m else None)


def blur_record(experiment, mask, condition, keys):
    """Bilinen yapay bulanıklık alanıyla görüntüden tahmin edilen maskeyi kıyasla.

    Bu kıyas özgün sahnedeki doğal bulanıklığın gerçek etiketini içermez.
    """
    left, right = experiment.blur_estimates()
    chosen = left > 0
    result = dict(**keys, **experiment.diagnostics(),
                  left_detected=int(chosen.sum()), right_detected=int((right > 0).sum()),
                  pixels=chosen.size, tp=None, fp=None, fn=None, tn=None,
                  precision=None, recall=None, background_detection_rate=None)
    if condition in ("blur", "mixed"):
        tp, fp = int((chosen & mask).sum()), int((chosen & ~mask).sum())
        fn, tn = int((~chosen & mask).sum()), int((~chosen & ~mask).sum())
        result.update(tp=tp, fp=fp, fn=fn, tn=tn, precision=tp/(tp+fp) if tp+fp else None,
                      recall=tp/(tp+fn) if tp+fn else None,
                      background_detection_rate=fp/(fp+tn) if fp+tn else None)
    return result


def evaluate_scene(job):
    """Sahneyi bir kez açıp referans etiketini yalnız puanlama katmanına ver."""
    root, dataset, scene, width, names, conditions, seed = job
    cv2.setNumThreads(1)
    p = load_scene(root, dataset, scene, max_width=width)
    valid = np.isfinite(p.truth) & (p.truth > 0) & (p.truth < 5000)
    cutoff = THRESHOLDS[dataset]
    records, diagnostics = [], []
    for condition in conditions:
        left, right, roi = make_condition(p.left, p.right, condition, scene_seed(seed, dataset, scene))
        experiment = StereoExperiment(left, right, p.count)
        common = dict(dataset=dataset, scene=scene, condition=condition)
        regions = {"all": valid}
        if roi is not None and not roi.all():
            regions.update(roi=valid & roi, outside=valid & ~roi)
        # Ham SGBM her kolda aynı karşılaştırma tabanıdır. Final tablosunda
        # ayrı aday olarak yayımlanmasa da eşlenmiş fark için bir kez ölçülür.
        raw_source = experiment.raw / p.scale
        raw_scores = {region: score(raw_source, p.truth, mask, cutoff) for region, mask in regions.items()}
        for method in names:
            # GT değeri, görüntü dosyasının özgün piksel birimini korur.
            pred_source = raw_source if method == "raw" else predict_method(experiment, method) / p.scale
            for region, mask in regions.items():
                s = raw_scores[region] if method == "raw" else score(pred_source, p.truth, mask, cutoff)
                b = s["bad_pct"]
                records.append(dict(**common, method=method, region=region,
                                    width=left.shape[1], height=left.shape[0], scale=p.scale,
                                    original_width=p.original_width, original_height=p.original_height,
                                    disparities=p.count, threshold_source_px=cutoff, **s,
                                    delta_raw_pp=b-raw_scores[region]["bad_pct"] if b is not None else None))
        diagnostics.append(blur_record(experiment, roi, condition, common))
    return records, diagnostics


def summarize(rows):
    """Eşlenmiş farkları sahne başına eşit ağırlıkla özetle; eksik etiketi say."""
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in ("dataset", "condition", "region", "method"))].append(row)
    for (dataset, condition, region, method), group in sorted(groups.items()):
        measured = [r for r in group if r["n_gt"]]
        e = [r["mae_valid_px"] for r in measured if r["mae_valid_px"] is not None]
        def avg(key):
            return mean(r[key] for r in measured) if measured else None
        yield dict(dataset=dataset, condition=condition, region=region, method=method,
                   pairs=len(group), measured_pairs=len(measured), bad_macro_pct=avg("bad_pct"),
                   coverage_macro_pct=avg("coverage_pct"), mae_valid_macro_px=mean(e) if e else None,
                   delta_raw_pp=avg("delta_raw_pp"), wins=sum(r["delta_raw_pp"] < 0 for r in measured),
                   ties=sum(r["delta_raw_pp"] == 0 for r in measured), losses=sum(r["delta_raw_pp"] > 0 for r in measured))


def write_csv(path, rows):
    """Tam dosyayı atomik olarak yayımla; yarım CSV'nin sonuç sayılmasını önle."""
    if not rows:
        raise ValueError(f"Boş çıktı: {path}")
    tmp = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    try:
        with tmp.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA, help="Veri kökü; STEREO_DATA_DIR ayarını geçersiz kılar")
    parser.add_argument("--datasets", nargs="+", choices=THRESHOLDS, default=list(THRESHOLDS))
    parser.add_argument("--conditions", nargs="+", choices=CONDITIONS, default=["clean"])
    parser.add_argument("--limit", type=int, default=3, help="Veri kümesi başına sahne; 0=tümü")
    parser.add_argument("--max-width", type=int, default=384, help="Çalışma genişliği; 0=özgün girdi")
    parser.add_argument("--profile", choices=("final", "all"), default="final",
                        help="final: seçilmiş beş yöntem; all: tüm adayların geniş taraması")
    parser.add_argument("--rounds", type=int, help="Yalnız all profilinde 1–N tur (varsayılan 3)")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--seed", type=int, default=19631)
    parser.add_argument("--out", type=Path, help="Varsayılan: fatih_deneyleri/results/ilk_bes veya tum_adaylar_yeniden")
    args = parser.parse_args()
    if args.limit < 0 or args.max_width < 0 or args.workers < 1 or args.seed < 0:
        parser.error("limit, max-width ve seed negatif olamaz; worker pozitif olmalı.")
    if len(set(args.conditions)) != len(args.conditions) or len(set(args.datasets)) != len(args.datasets):
        parser.error("Koşullar ve veri kümeleri tekrar edemez.")
    try:
        names = experiment_methods(args.profile, args.rounds)
    except ValueError as error:
        parser.error(str(error))
    output_name = "ilk_bes" if args.profile == "final" else "tum_adaylar_yeniden"
    if args.out is None:
        args.out = Path(__file__).resolve().parent / "results" / output_name
    # Ayrı profillerin aynı çift/özet dosyalarının üzerine yazmasını önle.
    metadata_path = args.out / "run.json"
    if (args.out / "pairs.csv").exists():
        previous = json.loads(metadata_path.read_text(encoding="utf-8-sig")) if metadata_path.exists() else {}
        if previous.get("methods") != list(names) or previous.get("profile") != args.profile:
            parser.error("--out başka bir deneye ait; bu koşu için yeni bir klasör seçin.")
    selection = {d: sampled_scenes(args.data, d, args.limit, args.seed) for d in args.datasets}
    jobs = [(args.data, d, s, args.max_width, names, args.conditions, args.seed)
            for d, scenes in selection.items() for s in scenes]
    rows, diagnostics = [], []
    # Alt süreçler ayrı OpenCV motorları ve ZIP tanıtıcıları kullanır.
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i, (batch, info) in enumerate(pool.map(evaluate_scene, jobs), 1):
            rows.extend(batch)
            diagnostics.extend(info)
            if i % 10 == 0 or i == len(jobs):
                print(f"{i}/{len(jobs)} sahne tamamlandı", flush=True)
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "pairs.csv", rows)
    write_csv(args.out / "summary.csv", list(summarize(rows)))
    write_csv(args.out / "diagnostics.csv", diagnostics)
    sources = ["run_benchmark.py", "stereo_data.py", "stereo_methods.py"]
    if "edge_median" in names:
        sources.append("ek_yontem.py")
    hashes = {name: hashlib.sha256(Path(__file__).resolve().with_name(name).read_bytes()).hexdigest()
              for name in sources}
    metadata = dict(datasets=selection, conditions=args.conditions, working_max_width=args.max_width,
                    thresholds_in_source_pixels=THRESHOLDS, methods=names, rounds=args.rounds or 3,
                    profile=args.profile,
                    seed=args.seed, cv2=cv2.__version__, numpy=np.__version__, code_sha256=hashes,
                    pairs_csv_rows=len(rows), selection="sorted strata; seeded choice per stratum",
                    scoring="finite positive GT below 5000; missing prediction is a bad pixel; gap strictly greater than threshold")
    temp = args.out / f"run.{os.getpid()}.tmp"
    temp.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(args.out / "run.json")


if __name__ == "__main__":
    main()
