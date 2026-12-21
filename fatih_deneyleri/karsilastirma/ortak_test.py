"""Aynı çift, çalışma ızgarası ve değerlendirme maskesiyle iki projeyi yeniden çalıştır.

Her çiftte iki bağımsız görüntü kopyasının ve ortak referansın içerik özetleri
kontrol edilir. Yöntemlerin iç dönüşümleri serbesttir. Son eşleştirici her iki
projede de aynı gri SGBM'dir. Makale ağırlığı veya yayımlanmış skor kullanılmaz.
"""
import argparse
import csv
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from functools import lru_cache
from pathlib import Path
from statistics import mean
from zipfile import ZipFile
import atexit

import cv2
import numpy as np

from fatih_deneyleri.ek_yontem import edge_weighted_median
from fatih_deneyleri.run_benchmark import score, write_csv
from .run_recep import verify_archive, ARCHIVE, archive_digest, frozen_modules
from fatih_deneyleri.stereo_data import DEFAULT_DATA, THRESHOLDS, list_scenes, load_scene
from fatih_deneyleri.stereo_methods import StereoExperiment, method_names

ROOT = Path(__file__).resolve().parent
METHODS = (*method_names(3), "edge_median", "mgsr")


def array_id(array):
    """Şekil ve dtype ile birlikte C sıralı baytları özetle."""
    data = np.ascontiguousarray(array)
    digest = hashlib.sha256()
    digest.update(f"{data.dtype.str}:{data.shape}:".encode("ascii"))
    digest.update(memoryview(data).cast("B"))
    return digest.hexdigest()


@lru_cache(maxsize=1)
def original_mgsr():
    """Her işçi özgün arşivi bir kez açar; kaynak kodu dondurulmuş sürümdür."""
    stack = ExitStack()
    verify_archive(ARCHIVE)
    atexit.register(stack.close)
    archive = stack.enter_context(ZipFile(ARCHIVE))
    common, _, _ = stack.enter_context(frozen_modules(archive))
    return common.auto_restore


def run_pair(job):
    root, dataset, scene, width = job
    cv2.setNumThreads(1)
    p = load_scene(root, dataset, scene, max_width=width)
    mask = np.isfinite(p.truth) & (p.truth > 0) & (p.truth < 5000)
    if not mask.any():
        raise ValueError(f"Etiketsiz çift: {dataset}/{scene}")
    pair = p.left, p.right
    other_pair = tuple(im.copy() for im in pair)
    hashes = tuple(array_id(im) for im in pair)
    gt_id, mask_id = array_id(p.truth), array_id(mask)
    if tuple(map(array_id, other_pair)) != hashes:
        raise ValueError("İki uygulamanın görüntüleri farklı.")
    # Orijinal MGSR girişleri BGR'dir. Çıktıdaki iki onarılmış görüntüyü
    # Fatih'in diğer kollarıyla aynı gri SGBM parametrelerine veriyoruz.
    repaired = original_mgsr()(*other_pair, {"ndisp": p.count, "width": p.left.shape[1]})
    mgsr_disp = StereoExperiment(*repaired, p.count).predict("raw")
    experiment = StereoExperiment(*pair, p.count)
    identity = dict(dataset=dataset, scene=scene, width=p.left.shape[1], height=p.left.shape[0],
                    source_width=p.original_width, source_height=p.original_height, scale=p.scale,
                    search=p.count, threshold=THRESHOLDS[dataset], left_sha256=hashes[0],
                    right_sha256=hashes[1], gt_sha256=gt_id, mask_sha256=mask_id)
    case_id = hashlib.sha256(json.dumps(identity, sort_keys=True).encode("utf-8")).hexdigest()
    rows = []
    for name in METHODS:
        if name == "edge_median":
            disp = edge_weighted_median(p.left, experiment.raw)
        elif name == "mgsr":
            disp = mgsr_disp
        else:
            disp = experiment.predict(name)
        if disp.shape != p.truth.shape:
            raise ValueError("Tahmin ve referans ızgarası uyuşmuyor.")
        values = score(disp/p.scale, p.truth, mask, THRESHOLDS[dataset])
        rows.append(dict(dataset=dataset, scene=scene, case_id=case_id, method=name, **values))
    if (tuple(map(array_id, pair)) != hashes or tuple(map(array_id, other_pair)) != hashes
            or array_id(p.truth) != gt_id or array_id(mask) != mask_id):
        raise RuntimeError(f"Girdi, referans veya maske değişti: {dataset}/{scene}")
    return dict(case_id=case_id, **identity), rows


def summarize(rows):
    references = {(r["dataset"],r["scene"]): r for r in rows if r["method"] == "mgsr"}
    for dataset in dict.fromkeys(r["dataset"] for r in rows):
        for method in METHODS:
            selected = [r for r in rows if r["dataset"] == dataset and r["method"] == method]
            diffs = [r["bad_pct"]-references[dataset,r["scene"]]["bad_pct"] for r in selected]
            yield dict(dataset=dataset, method=method, pairs=len(selected), threshold_px=THRESHOLDS[dataset],
                       bad_macro_pct=mean(r["bad_pct"] for r in selected),
                       coverage_macro_pct=mean(r["coverage_pct"] for r in selected),
                       delta_mgsr_pp=mean(diffs), wins_mgsr=sum(d<0 for d in diffs),
                       ties_mgsr=sum(d==0 for d in diffs), losses_mgsr=sum(d>0 for d in diffs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "ortak_test")
    parser.add_argument("--max-width", type=int, default=384)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int, default=0, help="Küme başına ilk N çift; 0 tümü.")
    args = parser.parse_args()
    if args.workers < 1 or args.max_width < 0 or args.limit < 0:
        parser.error("workers pozitif, çözünürlük ve limit negatif olmayan tamsayı olmalı")
    verify_archive(ARCHIVE)
    jobs = [(args.data, ds, scene, args.max_width) for ds in THRESHOLDS
            for scene in list_scenes(args.data, ds)[:args.limit or None]]
    manifest, rows = [], []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i, (entry, results) in enumerate(pool.map(run_pair, jobs), 1):
            manifest.append(entry)
            rows.extend(results)
            if i % 25 == 0 or i == len(jobs):
                print(f"{i}/{len(jobs)}", flush=True)
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "manifest.csv", manifest)
    write_csv(args.out / "pairs.csv", rows)
    write_csv(args.out / "summary.csv", list(summarize(rows)))
    check = None
    prior = ROOT.parent / "fatih_deneyleri" / "results" / "clean" / "pairs.csv"
    if prior.exists() and args.max_width == 384 and args.data.resolve() == DEFAULT_DATA.resolve():
        with prior.open(encoding="utf-8-sig", newline="") as f:
            ref = {(r["dataset"],r["scene"],r["method"]):r for r in csv.DictReader(f)
                   if r["condition"]=="clean" and r["region"]=="all"}
        ours = [r for r in rows if r["method"] != "mgsr"]
        for r in ours:
            old = ref[r["dataset"], r["scene"], r["method"]]
            if any(int(old[k]) != r[k] for k in ("n_pred","n_gt","n_bad")):
                raise ValueError(f"Önceki ölçüm değişti: {r['dataset']}/{r['scene']}/{r['method']}")
        check = len(ours)
    meta = dict(methods=METHODS, total_pairs=len(manifest), rows=len(rows),
                prior_fatih_exact_pixel_counts=check, mgsr_zip_sha256=archive_digest(), max_width=args.max_width,
                numpy=np.__version__, cv2=cv2.__version__, metric="finite GT > 0 and < 5000; missing=bad; strict > threshold; per-pair macro",
                common_matcher="StereoExperiment.raw gray SGBM 3WAY 5x5", source_code_sha256={
                    path.relative_to(ROOT.parent).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in (Path(__file__), ROOT / "run_recep.py", *(ROOT.parent / "fatih_deneyleri" / n for n in
                                  ("run_benchmark.py", "stereo_data.py", "stereo_methods.py", "ek_yontem.py")))})
    (args.out/"run.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
