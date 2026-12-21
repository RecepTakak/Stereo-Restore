"""Recep'in 23 Middlebury 2014 perfect sahnesinden yerelde bulunanları doğrular.

Sağ kamera girdisi, arşivdeki captured/exposure/lighting sırasıyla im1.png,
im1E.png, im1L.png dosyasıdır. Bunlar gerçek çekimlerdir ve tohum kullanılmaz.
    python -m karsilastirma.recep_m2014 --data datasets/data
--data altına Adirondack-perfect veya Adirondack gibi adlarla sahne konabilir.
"""
import argparse
import hashlib
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np

from .ortak_test import array_id
from fatih_deneyleri.run_benchmark import write_csv
from .run_recep import verify_archive, ARCHIVE, HERE, METRICS, archive_rows, evaluate_case, frozen_modules
from fatih_deneyleri.stereo_data import DEFAULT_DATA, read_image


METHODS = ("raw", "exposure_blur", "exposure", "transfer_1", "transfer_2", "transfer_3")
RIGHT_IMAGE = {"captured": "im1.png", "exposure": "im1E.png", "lighting": "im1L.png"}


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA / "data")
    parser.add_argument("--variant-data", type=Path, help="im1E/im1L için ayrı çekim kökü (isteğe bağlı)")
    parser.add_argument("--out", type=Path, default=HERE / "results" / "ortak_test")
    args = parser.parse_args()
    cv2.setNumThreads(1)
    verify_archive(ARCHIVE)
    manifest, paired, inventory = [], [], []
    with ZipFile(ARCHIVE) as z, frozen_modules(z) as (common, middlebury, _):
        archive = archive_rows(z, "development", "m2014")
        for expected in archive:
            scene, kind = expected["scene"], expected["kind"]
            folder = next((p for p in (args.data / (scene+"-perfect"), args.data / scene)
                           if (p / "disp0.pfm").is_file()), None)
            if not folder:
                inventory.append(dict(scene=scene, condition=kind, status="sahne_yok"))
                continue
            right_file = folder / RIGHT_IMAGE[kind]
            if not right_file.is_file() and args.variant_data and kind != "captured":
                right_file = next((p / RIGHT_IMAGE[kind] for p in
                                   (args.variant_data / (scene+"-perfect"), args.variant_data / scene)
                                   if (p / RIGHT_IMAGE[kind]).is_file()), right_file)
            if not right_file.is_file():
                inventory.append(dict(scene=scene, condition=kind, status="sag_cekim_yok"))
                continue
            lp, gt_file, cal_file = folder / "im0.png", folder / "disp0.pfm", folder / "calib.txt"
            original = read_image(lp), read_image(right_file)
            gt = middlebury.read_pfm(gt_file)
            grid, target, cal, scale = middlebury.quarter(original, gt, middlebury.calib(folder))
            mask = np.isfinite(target)
            identity = dict(scene=scene, condition=kind, left_file=lp.name, right_file=right_file.name,
                            left_file_sha256=file_hash(lp), right_file_sha256=file_hash(right_file),
                            gt_file_sha256=file_hash(gt_file), calibration_sha256=file_hash(cal_file),
                            left_grid_sha256=array_id(grid[0]), right_grid_sha256=array_id(grid[1]),
                            gt_grid_sha256=array_id(target), mask_sha256=array_id(mask),
                            width=target.shape[1], height=target.shape[0], scale=scale)
            case = (scene, expected["frame"], (kind, expected["level"], expected["views"]), grid,
                    target, scale, cal)
            rows = evaluate_case("m2014", case, common, METHODS, include_edge_median=False)
            raw = next(r for r in rows if (r["matcher"],r["method"]) == ("recep_color","raw"))
            mgsr = next(r for r in rows if (r["matcher"],r["method"]) == ("recep_color","mgsr"))
            # Özgün görüntü dosyalarının özetleri makalede yok. Beş metrik
            # üzerinden uyuşma, arşivle bizim aramızdaki tekrarlanabilirlik kontrolüdür.
            differences = {k: abs(float(raw[k])-float(expected["raw_sgbm_"+k])) for k in METRICS}
            if any(delta > 1e-5 for delta in differences.values()):
                raise ValueError(f"Arşivle uyuşmayan özgün ham metrikler: {scene}/{kind} {differences}")
            if (array_id(grid[0]), array_id(grid[1]), array_id(target), array_id(mask)) != (
                identity["left_grid_sha256"],identity["right_grid_sha256"],identity["gt_grid_sha256"],identity["mask_sha256"]
            ):
                raise ValueError("Yöntem çağrısı girdileri değiştirdi.")
            identity.update(raw_signature_max_abs_delta=max(differences.values()),
                            archived_color_mgsr_bad2=float(expected["auto_sgbm_bad2"]),
                            measured_color_mgsr_bad2=mgsr["bad2"])
            manifest.append(identity)
            paired.extend(rows)
            inventory.append(dict(scene=scene, condition=kind, status="dogrulandi"))
    if not paired:
        raise ValueError("Arşivle ortak perfect çekimi bulunamadı.")
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "recep_m2014_manifest.csv", manifest)
    write_csv(args.out / "recep_m2014_ciftler.csv", paired)
    write_csv(args.out / "recep_m2014_envanter.csv", inventory)
    print(f"{len(manifest)}/{len(inventory)} ortak fiziksel çift/koşul doğrulandı.")


if __name__ == "__main__":
    main()
