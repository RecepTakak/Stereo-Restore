"""Recep'in dondurulmuş deneyleriyle Fatih'in final yöntemlerinin Bad-2 karşılaştırması.

ETH3D deneyleri 27 sahneye 22 koşul uygulayan özgün kodu, tohumları ve tam
çözünürlüğü kullanır. Arşivdeki renkli ham SGBM ölçüsü yeniden sınanır. Renkli
MGSR için arşivden okunan ve burada tekrar hesaplanan sonuçlar ayrı etiketlenir.
Yerel Middlebury çalıştırması run_recep içindeki değişmemiş eşli protokolü kullanır.
"""
import argparse
import csv
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import ExitStack
from functools import lru_cache
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile
import atexit
import sys

import cv2
import numpy as np

from fatih_deneyleri.ek_yontem import edge_weighted_median
from .ortak_test import array_id
from fatih_deneyleri.run_benchmark import write_csv
from .run_recep import (verify_archive, ARCHIVE, archive_digest, METRICS, PREFIX, archive_rows, evaluate_case,
                       frozen_modules, local_cases)
from fatih_deneyleri.stereo_data import DEFAULT_DATA, load_pair
from fatih_deneyleri.stereo_methods import StereoExperiment, method_names

OUT = Path(__file__).resolve().parent / "results" / "ortak_test"


@lru_cache(maxsize=1)
def sources():
    """Kayıtlı kaynak ZIP doğrulandıktan sonra yalnız gereken modülleri aç."""
    verify_archive(ARCHIVE)
    cv2.setNumThreads(1)
    ctx = ExitStack()
    atexit.register(ctx.close)
    archive = ctx.enter_context(ZipFile(ARCHIVE))
    common, mb, _ = ctx.enter_context(frozen_modules(archive))
    directory = Path(ctx.enter_context(TemporaryDirectory()))
    with ZipFile(BytesIO(archive.read(PREFIX + "provenance/frozen.zip"))) as original:
        for member in ("evaluation/dataset.py", "weather_cases.py"):
            (directory / Path(member).name).write_bytes(original.read(member))
    # weather_cases, kendi sürümündeki lens_flare_layer fonksiyonunu import eder.
    sys.path.insert(0, str(directory))
    spec = spec_from_file_location("recep_weather_cases", directory/"weather_cases.py")
    weather = module_from_spec(spec)
    spec.loader.exec_module(weather)
    sys.path.pop(0)
    return archive, common, mb, weather


def close_signature(vals, row, prefix):
    """Görüntü kimliğinin kanıtı olarak tek bir özet yerine beş ölçüyü kullan."""
    return all(abs(float(vals[k])-float(row[prefix+k])) < 1e-5 for k in METRICS)


def measured(suite, scope, scene, frame, kind, level, views, region, matcher, method,
             values, origin, archive_ref, arrays):
    return dict(dataset=suite, scope=scope, scene=scene, frame=frame, group=kind,
                level=level, views=views, region=region, matcher=matcher, method=method,
                bad2=float(values["bad2"]), coverage=float(values["coverage"]),
                mae_valid_px=values["mae"], n_gt=int(values["pixels"]), origin=origin,
                archive_ref=archive_ref, **arrays)


def ids(pair, truth, mask):
    return dict(left_sha256=array_id(pair[0]), right_sha256=array_id(pair[1]),
                truth_sha256=array_id(truth), mask_sha256=array_id(mask))


def gray_scene(job):
    """Yalnız ortak eşleyicide MGSR'yi ölç; tüm adayları yeniden çalıştırma."""
    root, scene, references, dest = job
    start = perf_counter()
    archive, common, _, weather = sources()
    archive_table = [r for r in archive_rows(archive, "development", "eth3d") if r["scene"] == scene]
    archived = {(r["kind"], r["level"], r["views"]): r for r in archive_table}
    clean_left, clean_right, truth, _ = load_pair(root, "eth3d", scene)
    truth[~np.isfinite(truth)] = np.nan
    truth_mask = np.isfinite(truth)
    cal = dict(width=clean_left.shape[1], ndisp=128)
    clean = clean_left, clean_right
    # Özgün karışımlarda tek kameraya verilen hasarın tarafı sahneye özeldir.
    side = next(r["views"] for r in archive_table if r["kind"] == "gaussian+impulse")
    mixtures = dict(weather.mixtures(clean, scene, side, 19631))
    color = common.make_sgbm(cal)
    output = []
    for ref in references:
        condition = ref["group"], ref["level"], ref["views"]
        kind, level, views = condition
        if "+" in kind:
            pair = mixtures[condition]
        else:
            strength = int(level) if level.isdecimal() else float(level)
            pair, _ = weather.damage(clean, scene, kind, strength, views, 19631)
        hashes = ids(pair, truth, truth_mask)
        if any(ref[k] != v for k, v in hashes.items()):
            raise ValueError(f"Görüntü, etiket veya maske eşleşmedi: {scene}, {condition}")
        if (ref["numpy_version"],ref["opencv_version"]) != (np.__version__,cv2.__version__):
            raise ValueError(f"İlk beş yöntemden farklı deney ortamı: {scene}, {condition}")
        restored = common.auto_restore(*pair, cal)
        pred = StereoExperiment(*restored, 128).predict("raw")
        score = common.score(pred, truth)
        # Aynı restorasyonun özgün renkli eşleyicideki sonucu, arşive karşı ek denetimdir.
        color_score = common.score(common.disparity_pixels(color.compute(*restored)), truth)
        row = dict(ref, matcher="final_gray", method="mgsr", bad2=score["bad2"],
                   coverage=score["coverage"], mae_valid_px=score["mae"], n_gt=score["pixels"], origin="yerel")
        row.update(color_bad2_local=color_score["bad2"],
                   color_five_metrics_match=int(close_signature(color_score, archived[condition], "auto_sgbm_")))
        output.append(row)
    write_csv(dest/f"{scene}.csv", output)
    return scene, len(output), perf_counter()-start


def eth_scene(job):
    root, scene_index, scene, check_gray, dest = job
    start = perf_counter()
    archive, common, _, weather = sources()
    native = [r for r in archive_rows(archive, "development", "eth3d") if r["scene"] == scene]
    clean_left, clean_right, truth, _ = load_pair(root, "eth3d", scene)
    truth[~np.isfinite(truth)] = np.nan
    cal = dict(width=clean_left.shape[1], ndisp=128)
    clean = clean_left, clean_right
    side = ("left", "right")[scene_index % 2]
    mixtures = dict(weather.mixtures(clean, scene, side, 19631))
    raw_color = common.make_sgbm(cal)
    output = []
    for r in native:
        kind, level, views = r["kind"], r["level"], r["views"]
        repeat_droplets = check_gray in ("droplets", "droplets_all")
        if repeat_droplets and "droplets" not in kind:
            continue
        if "+" in kind:
            pair = mixtures.pop((kind, level, views))
        else:
            # Özgün crc32 tohumu str(strength) içerir. "4" ve "4.0" farklıdır.
            strength = int(level) if level.isdecimal() else float(level)
            pair, _ = weather.damage(clean, scene, kind, strength, views, 19631)
        array_ids = ids(pair, truth, np.isfinite(truth))
        signature = common.score(common.disparity_pixels(raw_color.compute(*pair)), truth)
        scope = "recep_archived_match" if close_signature(signature, r, "raw_sgbm_") else "local_unmatched"
        base = ("eth3d_original", scope, scene, "", kind, level, views, "all")
        ref = f"results/development/eth3d.csv/{scene}/{kind}/{level}/{views}"
        output.append(measured(*base, "recep_color", "raw", signature, "yerel", ref, array_ids))
        # Arşiv sonucu ancak aynı koşulun ham ölçüm imzası doğrulandıysa eşli tabloya girer.
        if scope == "recep_archived_match":
            auto = {k:r["auto_sgbm_"+k] for k in METRICS}
            output.append(measured(*base, "recep_color", "mgsr", auto, "arsiv", ref, array_ids))
        experiment = StereoExperiment(*pair, 128)
        for method in (*method_names(3), "edge_median"):
            pred = (edge_weighted_median(pair[0], experiment.raw) if method == "edge_median"
                    else experiment.predict(method))
            output.append(measured(*base, "final_gray", method, common.score(pred, truth),
                                   "yerel", ref, array_ids))
        if check_gray in ("all","droplets_all") or (check_gray == "clean" and kind == "clean") or (
                repeat_droplets and scope == "local_unmatched"):
            restored = common.auto_restore(*pair, cal)
            pred = StereoExperiment(*restored, 128).predict("raw")
            output.append(measured(*base, "final_gray", "mgsr", common.score(pred, truth),
                                   "yerel", ref, array_ids))
            if repeat_droplets and scope == "local_unmatched":
                color = common.disparity_pixels(raw_color.compute(*restored))
                output.append(measured(*base, "recep_color", "mgsr", common.score(color, truth),
                                       "yerel", ref, array_ids))
        if (array_id(pair[0]), array_id(pair[1])) != (array_ids["left_sha256"], array_ids["right_sha256"]):
            raise RuntimeError("Girdi deney içinde değişti")
    if (check_gray not in ("droplets","droplets_all") and mixtures) or len(native) != 22:
        raise ValueError(f"Eksik ETH3D koşulu: {scene}")
    for r in output:
        r.update(numpy_version=np.__version__, opencv_version=cv2.__version__)
    write_csv(dest/f"{scene}.csv", output)
    return scene, sum(r["method"]=="raw" and r["matcher"]=="recep_color" for r in output), sum(r["scope"]=="recep_archived_match" and r["method"]=="raw"
                                 and r["matcher"]=="recep_color" for r in output), perf_counter()-start


def local_run(root):
    archive, common, mb, _ = sources()
    signatures = {
        "mb21_default": (archive_rows(archive,"hidden","m2021_field15b"), "results/hidden/m2021_field15b.csv"),
        "mb14_perfect_default": (archive_rows(archive,"development","m2014"), "results/development/m2014.csv"),
    }
    for suite, case in local_cases(mb, root):
        scene, _, _, pair, truth, _, _ = case[:7]
        records = evaluate_case(suite, case, common, method_names(3))
        full = np.isfinite(truth)
        region_ids = {"all":ids(pair, truth, full)}
        if len(case) == 8:
            for name, extra in (("roi",case[7]), ("outside",~case[7])):
                region_ids[name] = dict(region_ids["all"], mask_sha256=array_id(full & extra))
        scope, ref = "local_control", ""
        if suite in signatures:
            table, name = signatures[suite]
            raw = next(r for r in records if r["method"]=="raw" and r["matcher"]=="recep_color")
            hits = [x for x in table if x["scene"]==scene and close_signature(raw,x,"raw_sgbm_")]
            scope = "recep_archived_match" if len(hits)==1 else "local_unmatched"
            if len(hits)==1:
                ref = f"{name}/{scene}/{hits[0]['frame']}/{hits[0]['kind']}"
        for r in records:
            row = measured(suite,scope,scene,r["frame"],r["kind"],r["level"],r["views"],r["region"],
                           r["matcher"],r["method"],r,"yerel",ref,region_ids[r["region"]])
            yield dict(row, numpy_version=np.__version__, opencv_version=cv2.__version__)


def stats(rows):
    buckets = defaultdict(list)
    for r in rows:
        for group in {"all", r["group"]}:
            buckets[r["scope"],r["dataset"],group,r["region"],r["matcher"],r["method"]].append(r)
    for (scope,dataset,group,region,matcher,method),sample in sorted(buckets.items()):
        valid_mae = [float(r["mae_valid_px"]) for r in sample if r["mae_valid_px"]!=""]
        yield dict(scope=scope,dataset=dataset,group=group,region=region,matcher=matcher,method=method,
                   pairs=len(sample),bad2_macro_pct=mean(float(r["bad2"]) for r in sample),
                   coverage_macro_pct=mean(float(r["coverage"]) for r in sample),
                   mae_valid_macro_px=mean(valid_mae) if valid_mae else "",
                   sources="+".join(sorted({r["origin"] for r in sample})))


def write_set(dest, tag, rows):
    write_csv(dest/f"recep_final_{tag}pairs.csv", rows)
    write_csv(dest/f"recep_final_{tag}methods.csv", list(stats(rows)))


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def color_checks(additional, rows):
    """Yeniden hesaplanan renkli MGSR'nin arşivden farkını yüzde puanla bildir."""
    fields = ("scene", "group", "level", "views")
    archived = {tuple(r[k] for k in fields): float(r["bad2"]) for r in rows
                if (r["dataset"],r["matcher"],r["method"],r["origin"])
                == ("eth3d_original","recep_color","mgsr","arsiv")}
    buckets = defaultdict(list)
    for r in additional:
        local = float(r["color_bad2_local"])
        published = archived[tuple(r[k] for k in fields)]
        for group in ("all", r["group"]):
            buckets[group].append((local, published, int(r["color_five_metrics_match"])))
    for group, values in sorted(buckets.items()):
        yield dict(dataset="eth3d_original", condition=group, trials=len(values),
                   color_mgsr_local_bad2=mean(x[0] for x in values),
                   color_mgsr_archived_bad2=mean(x[1] for x in values),
                   max_abs_pair_bad2_difference_pp=max(abs(x[0]-x[1]) for x in values),
                   matching_five_metric_signatures=sum(x[2] for x in values))


def run_metadata(rows):
    """Tekrarlanan sahneleri yeni çift gibi saymadan ortak deney kapsamını kaydet."""
    trials = defaultdict(list)
    for row in rows:
        if row["region"] == "all":
            trial = tuple(row[k] for k in ("dataset","scene","frame","group","level","views"))
            trials[trial].append(row)
    expected = set(method_names(3)) | {"edge_median"}
    for trial, measured_rows in trials.items():
        hashes = {tuple(r[k] for k in ("left_sha256","right_sha256","truth_sha256","mask_sha256"))
                  for r in measured_rows}
        arms = [r["method"] for r in measured_rows if r["matcher"] == "final_gray" and r["method"] != "mgsr"]
        if len(hashes) != 1 or set(arms) != expected or len(arms) != len(expected):
            raise ValueError(f"Eksik, yinelenen veya farklı girdiyle alınan yöntem sonucu: {trial}")
    baseline = [r for r in rows if (r["matcher"], r["method"], r["region"])
                == ("final_gray", "raw", "all")]
    eth = [r for r in baseline if r["dataset"] == "eth3d_original"]
    return {
        "archive_file": ARCHIVE.name,
        "archive_sha256": archive_digest(),
        "baseline_verified_metrics": list(METRICS),
        "absolute_tolerance_exclusive": 1e-5,
        "eth_physical_scenes": len({r["scene"] for r in eth}),
        "candidate_method_count_per_trial": len(expected),
        "locally_evaluated_trials": len(trials),
        "eth_conditions_per_scene": dict(sorted(Counter(r["scene"] for r in eth).items())),
        "local_trial_counts_by_scope": dict(sorted(Counter(r["scope"] for r in baseline).items())),
        "eth_trial_counts_by_runtime": dict(sorted(Counter(
            f"numpy={r['numpy_version']}, opencv={r['opencv_version']}" for r in eth).items())),
        "archive_mgsr_rows": sum(r["method"] == "mgsr" and r["origin"] == "arsiv" for r in rows),
        "rate": "Bad2_pct, arithmetic mean of per-trial percentages over all finite reference pixels",
    }


def top_five(rows):
    """Geniş tabloda referans MGSR, yalnız aynı çift kimlikleri varsa gösterilir."""
    selected = ("exposure_blur", "exposure", "transfer_1", "transfer_2", "transfer_3")
    table = defaultdict(lambda: defaultdict(dict))
    for r in rows:
        dataset, kind, roi = r["dataset"], r["group"], r["region"]
        if roi == "outside":
            continue
        if roi == "roi" and dataset != "mb21_controlled":
            continue
        key = (r["scene"],r["frame"],kind,r["level"],r["views"],r["left_sha256"],r["right_sha256"],
               r["truth_sha256"],r["mask_sha256"])
        grouping = {"all",kind} if dataset in {"eth3d_original","mb14_trainingH_EL","mb21_controlled"} else {"all"}
        if dataset=="mb21_controlled":
            grouping = {kind}
        for g in grouping:
            d = table[(r["scope"],dataset,g,roi)][r["matcher"],r["method"]]
            if key in d:
                raise ValueError("Aynı eşli deney iki kez geldi.")
            d[key] = (float(r["bad2"]),r["origin"])
    for (scope, dataset, group, region), models in sorted(table.items()):
        common = models["final_gray",selected[0]].keys()
        def matched(matcher, name):
            samples = models.get((matcher,name), {})
            if samples.keys()!=common:
                return "", ""
            return mean(x[0] for x in samples.values()), "+".join(sorted({v[1] for v in samples.values()}))
        points = {}
        for name in selected:
            metric, _ = matched("final_gray",name)
            if metric == "":
                raise ValueError("İlk beş yöntem için eşleşmeyen denemeler.")
            points[name] = metric
        mg, og = matched("final_gray","mgsr")
        mc, oc = matched("recep_color","mgsr")
        yield dict(scope=scope,dataset=dataset,condition=group,region=region,pairs=len(common),
                   **points,mgsr_shared_gray=mg,mgsr_shared_gray_source=og,
                   mgsr_original_color=mc,mgsr_original_color_source=oc,
                   metric="Bad2_pct", unit="trainingH_px" if dataset=="mb14_trainingH_EL" else "source_px")


def availability(rows):
    """Arşivdeki ana veri serilerinin hangilerinde ortak çalıştırma yapılabildi?"""
    mapping = [
        ("ETH3D etiketli","development","eth3d","eth3d_original","Tam çözünürlük; özgün 22 koşul/sahne; renkli başlangıcın beş ölçüsü yeniden hesaplandı."),
        ("Middlebury 2021 aynı ayar","hidden","m2021_field15b","mb21_default","Varsayılan çekimlerin arşiv satırları sayısal imzayla belirlendi."),
        ("Middlebury 2014 perfect","development","m2014","mb14_perfect_default","Üç standart perfect çekim; farklı ışık ve pozlama dosyaları yok."),
        ("Middlebury 2021 çapraz pozlama","hidden","cross_field15b","","Ham çoklu ambient çekimleri mevcut değil."),
        ("Middlebury 2005/06","development","m0506","","Çekimler yerel kaynaklarda bulunamadı."),
        ("Princeton","hidden","princeton_field15b","","Kalibre derinlik ve ham hava/ışık çekimleri bulunamadı."),
        ("DrivingStereo","development","driving","","Ham stereo ve karşılık gelen referans etiketleri bulunamadı."),
        ("Spring","development","spring","","Aynı karelerin stereo ve DSP5 dosyaları bulunamadı."),
        ("RobustSpring","development","robust","","Aynı kareler bulunamadı. Arşiv ölçütü R1 proxy."),
        ("StereoWaterdrop","development","water","","Özgün ıslak/kuru çekimler bulunamadı. Arşiv ölçütü R1 proxy."),
        ("ETH3D etiketsiz","development","ethclean","","Etiketsiz test kontrolünde Bad-2 ölçümü yapılamaz."),
    ]
    with ZipFile(ARCHIVE) as archive:
        for dataset, section, file, local, why in mapping:
            sample = [r for r in rows if r["dataset"]==local and r["region"]=="all" and
                      r["matcher"]=="final_gray" and r["method"]=="raw"]
            yield dict(dataset=dataset,archive_path=f"results/{section}/{file}.csv",
                       archived_trials=len(archive_rows(archive,section,file)),local_trials=len(sample),
                       raw_signature_matches=sum(r["scope"]=="recep_archived_match" for r in sample),
                       note=why)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--suite", choices=("local","eth3d","droplets","gray","merge"), required=True)
    parser.add_argument("--eth-gray-group", choices=("main","droplets"), default="main")
    parser.add_argument("--eth-mgsr-gray", choices=("all","clean","none"), default="clean")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.suite == "local":
        write_set(args.out, "local_", list(local_run(args.data)))
    elif args.suite in ("eth3d","droplets"):
        if args.suite=="droplets" and (np.__version__,cv2.__version__) != ("2.2.6","4.13.0"):
            parser.error("Damlacık tekrarı arşivde belirtilen NumPy 2.2.6 ve OpenCV 4.13.0 sürümlerini ister.")
        with ZipFile(ARCHIVE) as archive:
            scenes = sorted({r["scene"] for r in archive_rows(archive,"development","eth3d")})
        if len(scenes)!=27:
            raise ValueError("ETH3D sahne sayısı 27 olmalı")
        with TemporaryDirectory(prefix="recep_eth_") as tmp, ProcessPoolExecutor(args.workers) as pool:
            mode = args.eth_mgsr_gray
            if args.suite=="droplets":
                mode = "droplets_all" if args.eth_mgsr_gray=="all" else "droplets"
            futures = [pool.submit(eth_scene,(args.data,i,s,mode,Path(tmp))) for i,s in enumerate(scenes)]
            for future in as_completed(futures):
                print(future.result(),flush=True)
            rows = [row for scene in scenes for row in read(Path(tmp)/f"{scene}.csv")]
        write_set(args.out, "eth_droplets_" if args.suite=="droplets" else "eth_", rows)
    elif args.suite == "gray":
        # Bu aşama, ilk birleştirmeden sonra oluşan gerçek 594 girdi imzasını okur.
        rows = read(args.out/"recep_final_pairs.csv")
        group = args.eth_gray_group
        grouped = defaultdict(list)
        for r in rows:
            if ((r["dataset"],r["region"],r["method"],r["matcher"]) ==
                ("eth3d_original","all","raw","final_gray") and
                ("droplets" in r["group"]) == (group == "droplets")):
                grouped[r["scene"]].append(r)
        if len(grouped) != 27:
            raise ValueError("Gri MGSR için 27 fiziksel sahne bekleniyor.")
        with TemporaryDirectory(prefix="recep_eth_gray_") as tmp, ProcessPoolExecutor(args.workers) as pool:
            futures = [pool.submit(gray_scene,(args.data,s,grouped[s],Path(tmp))) for s in sorted(grouped)]
            for future in as_completed(futures):
                print(future.result(),flush=True)
            output = [r for s in sorted(grouped) for r in read(Path(tmp)/f"{s}.csv")]
        write_csv(args.out/f"recep_final_gray_{group}.csv",output)
    else:
        rows = read(args.out/"recep_final_local_pairs.csv") + read(args.out/"recep_final_eth_pairs.csv")
        extra_path = args.out/"recep_final_eth_droplets_pairs.csv"
        if extra_path.exists():
            # İlk çalıştırmada imzası tutmayan damlacık koşullarını dondurulmuş
            # sürümlerle yeniden çalıştırılan TÜM yöntemlerle birlikte değiştir.
            # Aynı koşulun farklı yazılım sürümündeki sonuçları tek satırda karışmaz.
            def key(r):
                return tuple(r[k] for k in ("dataset","scene","group","level","views"))
            missing = {key(r) for r in rows if r["scope"]=="local_unmatched"
                       and r["dataset"]=="eth3d_original" and "droplets" in r["group"]}
            extra = [r for r in read(extra_path) if key(r) in missing]
            if {key(r) for r in extra} != missing:
                raise ValueError("Beklenen dondurulmuş sürüm tekrarı eksik.")
            rows = [r for r in rows if key(r) not in missing] + extra
        for r in rows:
            # İki ilk geçiş sürüm kolonları eklenmeden kaydedildi. Arşivdeki
            # bu dosyalar 2.5.1/5.0.0 ile üretildi. Birleştiren Python farklı olabilir.
            r.setdefault("numpy_version", "2.5.1")
            r.setdefault("opencv_version", "5.0.0")
        gray_files = [args.out/f"recep_final_gray_{g}.csv" for g in ("main","droplets")]
        if all(p.exists() for p in gray_files):
            additional = [r for p in gray_files for r in read(p)]
            def gray_id(r):
                return tuple(r[k] for k in ("scene","group","level","views","left_sha256",
                                            "right_sha256","truth_sha256","mask_sha256"))
            reference_ids = {gray_id(r) for r in rows if r["dataset"]=="eth3d_original"
                             and r["matcher"]=="final_gray" and r["method"]=="raw"}
            if len(additional) != len(reference_ids) or {gray_id(r) for r in additional} != reference_ids:
                raise ValueError("MGSR ek tekrarında temel deneyle eşlenmeyen deneme var.")
            rows = [r for r in rows if not (r["dataset"]=="eth3d_original" and r["method"]=="mgsr"
                                           and r["matcher"]=="final_gray")]
            rows.extend({k:r[k] for k in rows[0]} for r in additional)
        metadata = run_metadata(rows)
        if all(p.exists() for p in gray_files):
            metadata["local_original_color_mgsr_checks_passed"] = sum(int(r["color_five_metrics_match"])
                                                                       for r in additional)
            metadata["local_original_color_mgsr_checks_total"] = len(additional)
            write_csv(args.out/"recep_final_renk_kontrol.csv",list(color_checks(additional,rows)))
        write_set(args.out, "", rows)
        write_csv(args.out/"recep_ilk5_hata.csv",list(top_five(rows)))
        write_csv(args.out/"recep_final_support.csv",list(availability(rows)))
        (args.out/"recep_final_run.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
