"""Beş kontrollü bozulmada, aynı gerçek çiftler üzerinde Fatih ve Recep'i sınar.

Çalıştırma: python -m karsilastirma.ortak_kosullar
Her bozulmanın sol/sağ girdileri ve yalnızca puanlamada kullanılan maskeler
SHA-256 özetleriyle saklanır. Bozukluk türü veya maskesi modele verilmez.
"""
from argparse import ArgumentParser
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
from statistics import mean

import cv2
import numpy as np

from fatih_deneyleri.ek_yontem import edge_weighted_median
from .ortak_test import METHODS, ROOT, array_id, original_mgsr
from fatih_deneyleri.run_benchmark import score, write_csv
from .run_recep import verify_archive, ARCHIVE, archive_digest
from fatih_deneyleri.stereo_data import DEFAULT_DATA, THRESHOLDS, load_scene, make_condition, sampled_scenes, scene_seed
from fatih_deneyleri.stereo_methods import StereoExperiment


CONDITIONS = ("blur", "contrast", "noise", "exposure", "mixed")


def evaluate_scene(job):
    root, dataset, scene, width, seed = job
    cv2.setNumThreads(1)
    pair = load_scene(root, dataset, scene, max_width=width)
    gt = pair.truth
    known = np.isfinite(gt) & (gt > 0) & (gt < 5000)
    manifest, scores = [], []
    for condition in CONDITIONS:
        left, right, roi = make_condition(pair.left, pair.right, condition, scene_seed(seed, dataset, scene))
        regions = {"all": known}
        if not roi.all():
            regions.update(roi=known & roi, outside=known & ~roi)
        fingerprints = {name: array_id(value) for name, value in
                        (("left", left), ("right", right), ("gt", gt), ("roi", roi))}
        mask_ids = {name: array_id(mask) for name, mask in regions.items()}
        left_copy, right_copy = left.copy(), right.copy()
        if (array_id(left_copy), array_id(right_copy)) != (fingerprints["left"], fingerprints["right"]):
            raise RuntimeError("İki yöntem için hazırlanan görüntüler farklı.")
        repaired = original_mgsr()(left_copy, right_copy, {"ndisp": pair.count, "width": left.shape[1]})
        experiment = StereoExperiment(left, right, pair.count)
        mgsr = StereoExperiment(*repaired, pair.count).raw
        key = dict(dataset=dataset, scene=scene, condition=condition)
        case = dict(**key, width=left.shape[1], height=left.shape[0], scale=pair.scale,
                    search=pair.count, threshold_original_px=THRESHOLDS[dataset],
                    **{name + "_sha256": value for name, value in fingerprints.items()},
                    all_mask_sha256=mask_ids["all"], roi_mask_sha256=mask_ids.get("roi", ""),
                    outside_mask_sha256=mask_ids.get("outside", ""))
        case_id = hashlib.sha256(json.dumps(case, sort_keys=True).encode("utf-8")).hexdigest()
        manifest.append(dict(case_id=case_id, **case))
        for name in METHODS:
            if name == "mgsr":
                prediction = mgsr
            elif name == "edge_median":
                prediction = edge_weighted_median(left, experiment.raw)
            else:
                prediction = experiment.predict(name)
            if prediction.shape != gt.shape:
                raise ValueError(f"Tahmin boyutu uyuşmadı: {case_id} / {name}")
            for region, mask in regions.items():
                values = score(prediction / pair.scale, gt, mask, THRESHOLDS[dataset])
                scores.append(dict(**key, case_id=case_id, region=region,
                                   mask_sha256=mask_ids[region], method=name, **values))
        # İki kolun ve puanlama kapsamının işlem sırasında değişmediğini doğrula.
        if any(array_id(a) != fingerprints[k] for k, a in (
            ("left", left_copy), ("right", right_copy), ("left", left),
            ("right", right), ("gt", gt), ("roi", roi)
        )) or any(array_id(mask) != mask_ids[region] for region, mask in regions.items()):
            raise RuntimeError(f"Değişen girdi veya referans bulundu: {case_id}")
    return manifest, scores


def summarize(scores):
    """Her kümenin ve eşit sayıda örnek içeren beş kümenin eşlenmiş özetini verir."""
    paired = {(r["case_id"], r["region"], r["method"]): r["bad_pct"] for r in scores}
    groups = defaultdict(list)
    for row in scores:
        for scope in (row["dataset"], "bes_kume"):
            groups[scope, row["condition"], row["region"], row["method"]].append(row)
    for (dataset, condition, region, method), group in sorted(groups.items()):
        if any(row["bad_pct"] is None for row in group):
            raise ValueError("Seçilen grupta etiketsiz ölçüm bölgesi var.")
        deltas = [r["bad_pct"] - paired[r["case_id"], region, "mgsr"] for r in group]
        raw_deltas = [r["bad_pct"] - paired[r["case_id"], region, "raw"] for r in group]
        yield dict(dataset=dataset, condition=condition, region=region, method=method,
                   pairs=len(group), bad_pct=mean(r["bad_pct"] for r in group),
                   coverage_pct=mean(r["coverage_pct"] for r in group),
                   delta_raw_pp=mean(raw_deltas), delta_mgsr_pp=mean(deltas),
                   wins_mgsr=sum(d < 0 for d in deltas),
                   ties_mgsr=sum(d == 0 for d in deltas), losses_mgsr=sum(d > 0 for d in deltas))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "ortak_test")
    parser.add_argument("--per-dataset", type=int, default=5)
    parser.add_argument("--seed", type=int, default=19631)
    parser.add_argument("--max-width", type=int, default=384)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.per_dataset <= 15 or args.workers < 1 or args.max_width < 0:
        parser.error("Beş küme dengesini korumak için 1–15 sahne seçin. İşçi sayısı pozitif olmalı.")
    verify_archive(ARCHIVE)
    jobs = [(args.data, dataset, scene, args.max_width, args.seed) for dataset in THRESHOLDS
            for scene in sampled_scenes(args.data, dataset, args.per_dataset, args.seed)]
    manifest, scores = [], []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i, (cases, rows) in enumerate(pool.map(evaluate_scene, jobs), 1):
            manifest.extend(cases)
            scores.extend(rows)
            print(f"{i}/{len(jobs)} sahne", flush=True)
    if len({c["case_id"] for c in manifest}) != len(jobs) * len(CONDITIONS):
        raise ValueError("Çift kimlikleri benzersiz değil.")
    prior = ROOT.parent / "fatih_deneyleri" / "results" / "full" / "pairs.csv"
    checked = 0
    if args.seed == 19631 and args.max_width == 384 and args.data.resolve() == DEFAULT_DATA.resolve() and prior.exists():
        key = ("dataset", "scene", "condition", "region", "method")
        with prior.open(encoding="utf-8-sig", newline="") as f:
            lookup = {tuple(row[k] for k in key): (int(row["n_gt"]), int(row["n_pred"]), int(row["n_bad"]))
                      for row in csv.DictReader(f)}
        for row in scores:
            if row["method"] != "mgsr":
                if lookup[tuple(row[k] for k in key)] != (row["n_gt"], row["n_pred"], row["n_bad"]):
                    raise ValueError("Önceki sonuçların piksel sayaçları yeniden üretilemedi.")
                checked += 1
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "kosul_manifest.csv", manifest)
    write_csv(args.out / "kosul_ciftler.csv", scores)
    write_csv(args.out / "kosul_ozet.csv", list(summarize(scores)))
    metadata = dict(seed=args.seed, per_dataset=args.per_dataset, maximum_width=args.max_width,
                    physical_input_pairs=len(jobs), condition_cases=len(manifest), records=len(scores),
                    validated_prior_fatih_rows=checked, mgsr_zip_sha256=archive_digest(),
                    bad_thresholds_source_px=THRESHOLDS, cases_per_dataset=5 * args.per_dataset,
                    numpy=np.__version__, opencv=cv2.__version__,
                    scoring="finite GT >0 and <5000; missing prediction or error > threshold is bad")
    (args.out / "kosul_run.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
