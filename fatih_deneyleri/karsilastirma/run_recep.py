"""Recep'in dondurulmuş MGSR kodu ile final yöntemlerini aynı çiftte karşılaştır.

local: yereldeki standart Middlebury 2021, üç perfect 2014 sahnesi ve
Middlebury eğitim paketindeki gerçek E/L pozlama-ışık varyantları.
cross/m2021/princeton: arşivdeki özgün veri okuyucularıyla aynı çift listesi.
archive: yalnızca Recep'in saklanmış CSV'lerinden koşul ortalamalarını üretir.
"""
import argparse
import csv
import os
from collections import defaultdict
from contextlib import contextmanager
from hashlib import sha256
from importlib import import_module
from io import StringIO
from itertools import islice
from pathlib import Path
from statistics import mean
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import cv2
import numpy as np

from .referans_arsivi import verify_archive
from fatih_deneyleri.stereo_data import DEFAULT_DATA, load_pair, read_image, make_condition
from fatih_deneyleri.stereo_methods import StereoExperiment, experiment_methods, predict_method


HERE = Path(__file__).resolve().parent
ARCHIVE = Path(os.environ.get("STEREO_RESTORE_ARCHIVE", HERE / "references" / "Stereo-Restore-main.zip")).expanduser()
PREFIX = "Stereo-Restore-main/"
METRICS = ("bad2", "coverage", "mae", "pixels", "bad1")


def archive_digest():
    """Deneyde kullanılan ZIP dosyasının bayt özetini sonuçlarla kaydet."""
    with ARCHIVE.open("rb") as stream:
        digest = sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_csv(path, rows):
    """Yarım dosyanın geçerli çıktı sanılmaması için son adımda taşı."""
    if not rows:
        raise ValueError("Hiç kayıt üretilmedi. Veri kökü ve sahne seçimini kontrol edin.")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    with partial.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    partial.replace(path)


def archive_rows(archive, section, name):
    raw = archive.read(f"{PREFIX}results/{section}/{name}.csv").decode("utf-8-sig")
    return list(csv.DictReader(StringIO(raw)))


def summarize_archive(archive, dest):
    """Özgün renkli SGBM, özgün Bad-2 yüzdeleri ve olgu başına eşit ağırlık."""
    groups = defaultdict(list)
    for suite in ("princeton", "cross", "m2021"):
        for row in archive_rows(archive, "hidden", suite + "_field15b"):
            key = row["kind"] if suite == "princeton" else "all"
            groups[suite, key].append(row)
            if suite == "princeton" and key == "one_bad":
                groups[suite, key + "_" + row["frame"].split("/")[0]].append(row)
    output = []
    for (suite, group), records in groups.items():
        raw = [float(row["raw_sgbm_bad2"]) for row in records]
        after = [float(row["auto_sgbm_bad2"]) for row in records]
        output.append(dict(source="recep_archived_field15b", suite=suite, group=group,
                           pairs=len(records), raw_bad2=mean(raw), mgsr_bad2=mean(after),
                           gain_pp=mean(raw)-mean(after),
                           wins=sum(y<x for x,y in zip(raw,after)),
                           ties=sum(y==x for x,y in zip(raw,after)),
                           losses=sum(y>x for x,y in zip(raw,after))))
    write_csv(dest / "recep_arsiv.csv", output)
    development = []
    for suite in ("m0506", "m2014", "eth3d", "driving", "spring", "robust", "water"):
        by_kind = defaultdict(list)
        for row in archive_rows(archive, "development", suite):
            by_kind[row["kind"]].append(row)
        # Su damlası / RobustSpring referansı temiz görüntüdeki stereo tahminidir.
        # Bu R1 değeri fiziksel disparite etiketine karşı Bad-2 değildir.
        proxy = suite in ("robust", "water")
        metric = "bad1" if proxy else "bad2"
        for kind, sample in by_kind.items():
            raw = [float(r[f"raw_sgbm_{metric}"]) for r in sample]
            after = [float(r[f"auto_sgbm_{metric}"]) for r in sample]
            development.append(dict(suite=suite, group=kind, pairs=len(sample),
                                    source="recep_development_archive",
                                    metric="R1_proxy" if proxy else "Bad2",
                                    raw_pct=mean(raw), mgsr_pct=mean(after),
                                    gain_pp=mean(raw)-mean(after)))
    write_csv(dest / "recep_arsiv_gelistirme.csv", development)


@contextmanager
def frozen_modules(archive):
    """Sabit SHA ile tanımlanan projeden yalnız gereken kaynakları yükle."""
    with TemporaryDirectory(prefix="stereo_mgsr_") as tmp:
        root = Path(tmp)
        for member in archive.namelist():
            name = member.removeprefix(PREFIX)
            if (name.startswith(("eval/", "methods/")) and
                    Path(name).suffix in (".py", ".json")):
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(member))
        saved_path = sys.path[:]
        sys.path[:0] = [str(root / "eval"), str(root)]
        try:
            yield (import_module("common"), import_module("middlebury"), import_module("princeton"))
        finally:
            sys.path[:] = saved_path


def as_case(scene, frame, case, pair, truth, scale, cal, engines):
    # Özgün okuyucunun ürettiği çift ve etiketlere dokunulmadan değerlendirmeye aktarılır.
    return scene, frame, case, pair, truth, scale, cal


def local_cases(middlebury, root):
    for suite, folder_root in (("mb21_default", root/"paper"/"middlebury2021"),
                               ("mb14_perfect_default", root/"data")):
        for folder in sorted(folder_root.iterdir()):
            if not (folder / "disp0.pfm").is_file():
                continue
            pair = tuple(read_image(folder / f"im{i}.png") for i in (0, 1))
            grid, gt, cal, scale = middlebury.quarter(
                pair, middlebury.read_pfm(folder / "disp0.pfm"), middlebury.calib(folder))
            yield suite, (folder.name, "default", ("captured", "", "none"), grid, gt, scale, cal)
            # Üç farklı fiziksel sahnede aynı sentetik giriş ve aynı değerlendirici
            # ile iki algoritmayı kıyasla. Bunlar arşivdeki gerçek pozlama çekimleri değildir.
            if suite == "mb21_default" and folder.name in {"artroom1", "chess1", "skates1"}:
                for setting in ("blur", "contrast", "exposure"):
                    left, right, mask = make_condition(*grid, setting)
                    yield "mb21_controlled", (folder.name, "controlled", (setting, "", "left"),
                                               (left, right), gt, scale, cal, mask)

    # Bunlar resmi trainingH paketinin hazır E/L çiftleri. Temel ızgara H olduğu
    # için eşiği tam çözünürlüğe çevirmiyoruz: etiket ve Bad-2, H pikselindedir.
    for scene, condition in (("Motorcycle", "control"), ("MotorcycleE", "exposure"),
                             ("Piano", "control"), ("PianoL", "lighting"), ("ArtL", "lighting")):
        left, right, truth, count = load_pair(root, "middlebury2014", scene)
        grid, gt, cal, scale = middlebury.quarter((left, right), truth, {"ndisp": count})
        views = "none" if condition == "control" else "right"
        yield "mb14_trainingH_EL", (scene, "trainingH", (condition, "", views), grid, gt, scale, cal)


def official_cases(suite, modules, args):
    """Princeton derinlik→disparite, kırpma ve çapraz pozlamayı özgün kod kurar."""
    _, middlebury, princeton = modules
    if suite == "local":
        yield from local_cases(middlebury, args.data)
    elif suite == "princeton":
        princeton.setup(args.data)
        princeton.evaluate = as_case
        scenes = args.scenes or princeton.SPLIT["hidden"]
        settings = args.settings or ("clear", *princeton.WEATHERS)
        for scene in scenes:
            for daytime in princeton.DAYTIMES:
                for shot in args.shots:
                    for setting in settings:
                        for case in princeton.run((scene, daytime, shot, setting)):
                            yield suite, case
    else:
        middlebury.setup(args.data)
        middlebury.evaluate = as_case
        for scene in args.scenes or [name for _, name in middlebury.tasks(suite)]:
            if suite == "m2014":
                stream = middlebury.m2014(scene)
            elif suite == "m0506":
                scene_dir = scene if isinstance(scene, Path) else next(
                    p for _, p in middlebury.tasks(suite) if p.name == scene)
                stream = middlebury.m0506(scene_dir)
            else:
                stream = middlebury.m2021(scene, suite == "cross")
            for case in stream:
                yield suite, case


def evaluate_case(suite, case, common, methods, *, include_edge_median=True):
    """Fatih kollarını ve MGSR karşılaştırmalarını aynı örnekten puanlar.

    Eski doğrulama çağrıları çekirdek SGBM kollarını verip ağırlıklı medyanı
    ayrıca bekler. CLI, seçimi tam liste olarak geçirip bu eklemeyi kapatır.
    """
    scene, frame, (kind, level, views), images, truth, scale, cal = case[:7]
    targets = {"all": truth}
    if len(case) == 8 and not case[7].all():
        for region, mask in (("roi", case[7]), ("outside", ~case[7])):
            if (np.isfinite(truth) & mask).any():
                targets[region] = np.where(mask, truth, np.nan)
    restored = common.auto_restore(*images, cal)
    # Sağlam karşılaştırma: MGSR ve tüm final kolları için aynı gri SGBM.
    # Ayrı renkli SGBM sütunları, Recep'in yayınladığı protokole köprüdür.
    count = 16 * ((int(cal["ndisp"])+15)//16)
    ours = StereoExperiment(*images, count)
    restored_experiment = StereoExperiment(*restored, count)
    records = []

    def record(name, matcher, prediction):
        for region, reference in targets.items():
            values = common.score(prediction / scale, reference)
            records.append(dict(suite=suite, scene=scene, frame=frame, kind=kind, region=region,
                                level=level, views=views, matcher=matcher, method=name,
                                width=truth.shape[1], height=truth.shape[0], scale=scale,
                                bad2_unit="trainingH_px" if suite=="mb14_trainingH_EL" else "source_px",
                                **{k: values[k] for k in METRICS}))

    engine = common.make_sgbm(cal)
    for name, pair in (("raw", images), ("mgsr", restored)):
        record(name, "recep_color", common.disparity_pixels(engine.compute(*pair)))
    candidates = tuple(methods)
    if include_edge_median and "edge_median" not in candidates:
        candidates += ("edge_median",)
    for method in candidates:
        record(method, "final_gray", predict_method(ours, method))
    record("mgsr", "final_gray", restored_experiment.predict("raw"))
    return records


def summarize_run(rows):
    groups = defaultdict(list)
    for row in rows:
        for group in {"all", row["kind"]}:
            groups[row["suite"], group, row["region"], row["matcher"], row["method"]].append(row)
    summary = []
    for (suite, group, region, matcher, method), cases in groups.items():
        summary.append(dict(suite=suite, group=group, region=region, matcher=matcher, method=method,
                            pairs=len(cases), bad2_macro=mean(r["bad2"] for r in cases),
                            coverage_macro=mean(r["coverage"] for r in cases),
                            valid_mae_px=mean(v for r in cases if (v:=r["mae"])!="")
                            if any(r["mae"]!="" for r in cases) else ""))
    return summary


def archive_check(archive, dest):
    """Piksel kimliği kanıtı saymadan beş renkli SGBM ölçüsünü arşivle denetle."""
    reference = {
        "mb21_default": archive_rows(archive, "hidden", "m2021_field15b"),
        "mb14_perfect_default": archive_rows(archive, "development", "m2014"),
    }
    with (dest / "recep_local_pairs.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    restored = {(r["suite"], r["scene"]): r for r in rows if r["matcher"] == "recep_color"
                and r["method"] == "mgsr" and r["region"] == "all"}
    checked = []
    for row in rows:
        suite = row["suite"]
        if suite not in reference or row["matcher"] != "recep_color" or row["method"] != "raw":
            continue
        candidates = [r for r in reference[suite] if r["scene"] == row["scene"]
                      and (suite == "mb21_default" or r["kind"] == "captured")]
        hits = [r for r in candidates if all(
            abs(float(row[k])-float(r["raw_sgbm_"+k])) < 1e-5 for k in METRICS)]
        after = restored[suite, row["scene"]]
        reference_after = hits[0] if len(hits) == 1 else None
        checked.append(dict(suite=suite, scene=row["scene"], candidate_count=len(candidates),
                            matching_metric_signatures=len(hits),
                            archived_frames=";".join(r["frame"] or "captured" for r in hits),
                            mgsr_signature_match=all(abs(float(after[k])-float(reference_after[
                                "auto_sgbm_"+k])) < 1e-5 for k in METRICS) if reference_after else "",
                            mgsr_bad2_diff_pp=(float(after["bad2"])-float(reference_after[
                                "auto_sgbm_bad2"])) if reference_after else ""))
    write_csv(dest / "recep_protokol_kontrol.csv", checked)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("archive","audit","local","cross","m2021","m2014","m0506","princeton"), default="local")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--scenes", nargs="+", help="Özgün veri kipinde seçilecek sahneler.")
    parser.add_argument("--settings", nargs="+", help="Princeton hava koşulları (örn. clear fog60).")
    parser.add_argument("--shots", nargs="+", type=int, default=list(range(10)))
    parser.add_argument("--profile", choices=("final", "all"), default="final",
                        help="Fatih'in seçilmiş beş yöntemini veya eski tüm adayları ölç.")
    parser.add_argument("--rounds", type=int, help="Yalnız all profilinde 1–N aktarım turu")
    parser.add_argument("--limit", type=int, help="Sadece hızlı kontrol için ilk N çift.")
    args = parser.parse_args()
    try:
        methods = experiment_methods(args.profile, args.rounds)
    except ValueError as error:
        parser.error(str(error))
    if args.limit is not None and args.limit < 1:
        parser.error("--limit en az 1 olmalı")
    if args.scenes and args.suite in ("local", "archive", "audit"):
        parser.error("--scenes yalnız özgün veri listesi kullanan m0506/m2014/m2021/cross/princeton ile geçerlidir.")
    if args.out is None:
        args.out = HERE / "results"
        if args.suite != "archive":
            profile_dir = "ilk_bes" if args.profile == "final" else "tum_adaylar_yeniden"
            args.out = args.out / profile_dir / "recep"
            if args.limit or args.scenes or args.settings or args.shots != list(range(10)):
                args.out = args.out / "alt_orneklem"
    if args.suite not in ("archive", "audit"):
        existing = args.out / f"recep_{args.suite}_pairs.csv"
        if existing.exists():
            with existing.open(encoding="utf-8-sig", newline="") as stream:
                recorded = {row["method"] for row in csv.DictReader(stream)
                            if row["matcher"] == "final_gray" and row["method"] != "mgsr"}
            if recorded != set(methods):
                parser.error("--out başka bir yöntem kümesinin sonuçlarını içeriyor; ayrı bir dizin seçin.")
    if args.suite not in ("local","archive","audit") and args.data == DEFAULT_DATA:
        parser.error("--data ile ZIP'in data/README.md belgesinde tarif edilen veri kökünü belirtin.")
    if args.suite == "audit" and not (args.out / "recep_local_pairs.csv").is_file():
        parser.error("Denetim için önce --suite local çalıştırın veya --out ile mevcut yerel sonuç klasörünü belirtin.")
    cv2.setNumThreads(1)
    verify_archive(ARCHIVE)
    with ZipFile(ARCHIVE) as archive:
        if args.suite == "archive":
            summarize_archive(archive, args.out)
            return
        if args.suite == "audit":
            archive_check(archive, args.out)
            return
        with frozen_modules(archive) as modules:
            cases = official_cases(args.suite, modules, args)
            rows = []
            for suite, case in islice(cases, args.limit):
                rows.extend(evaluate_case(suite, case, modules[0], methods, include_edge_median=False))
                print(suite, case[0], case[1], case[2], flush=True)
    write_csv(args.out / f"recep_{args.suite}_pairs.csv", rows)
    write_csv(args.out / f"recep_{args.suite}_summary.csv", summarize_run(rows))


if __name__ == "__main__":
    main()
