"""Dondurulmuş Scene Flow RAFT-Stereo'yu klasik yöntemlerin ortak testinde değerlendir.

Önce `python -m karsilastirma.ortak_raft`, iki projenin tam ortak sonuçları hazır olunca
`python -m karsilastirma.ortak_raft --join-only` çalıştırılır. İkinci adım, aynı girdi ve
etiketleri taşımayan bir kaydın eşlenmiş sonuç tablosuna girmesini engeller.

Omurganın kaynak dizini --repo, Scene Flow ağırlığı --checkpoint ile seçilir.
Çıkarım ayrıca PyTorch, SciPy ve opt-einsum kullanır. Eşleştirme adımı bu ek
paketlere gerek duymaz. Tüm Middlebury 2014 H çiftleri için örnek:
    python -m karsilastirma.ortak_raft --datasets middlebury2014 --limit 0 --out karsilastirma/results/ortak_test/raft_middlebury2014
"""
import argparse
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean
import sys

import cv2
import numpy as np

from .ortak_test import METHODS, array_id
from fatih_deneyleri.run_benchmark import score, write_csv
from fatih_deneyleri.stereo_data import DEFAULT_DATA, THRESHOLDS, load_scene, sampled_scenes


HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1] / "stereo_lab"
CHECKPOINT_SHA = "ba75bdcb379b4c3942d1e714565d0e66e6b2450a3da8129f54073302d67e0a6d"
DEFAULT_OUT = HERE / "results" / "ortak_test"
MODEL = "raft_stereo_sceneflow"
HASH_KEYS = ("left_sha256", "right_sha256", "gt_sha256", "mask_sha256")


def infer(args):
    """Sahne seçimini skorlardan önce yap. Ağa yalnız iki görüntü ver."""
    import torch


    checksum = hashlib.sha256(args.checkpoint.read_bytes()).hexdigest()
    if checksum != CHECKPOINT_SHA:
        raise ValueError("Beklenenden farklı RAFT-Stereo ağırlığı.")
    cv2.setNumThreads(1)
    torch.set_num_threads(args.threads)
    # Standart Scene Flow checkpoint'inin resmi RAFT-Stereo mimarisini kullan.
    from types import SimpleNamespace
    sys.path.insert(0, str(args.repo.resolve()))
    from core.raft_stereo import RAFTStereo
    config = SimpleNamespace(hidden_dims=[128, 128, 128], context_norm="batch",
                             n_gru_layers=3, n_downsample=2, shared_backbone=False,
                             slow_fast_gru=False, corr_levels=4, corr_radius=4,
                             corr_implementation="reg", mixed_precision=False)
    net = RAFTStereo(config)
    weights = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    net.load_state_dict({k.removeprefix("module."): v for k, v in weights.items()}, strict=True)
    net = net.to(args.device).eval().requires_grad_(False)
    from core.utils.utils import InputPadder

    selection = {ds: sampled_scenes(args.data, ds, args.limit, args.seed) for ds in args.datasets}
    records = []
    with torch.inference_mode():
        for ds, ids in selection.items():
            for scene in ids:
                pair = load_scene(args.data, ds, scene, max_width=args.width)
                mask = np.isfinite(pair.truth) & (pair.truth > 0) & (pair.truth < 5000)
                arrays = (pair.left, pair.right, pair.truth, mask)
                signatures = dict(zip(HASH_KEYS, map(array_id, arrays)))
                # PyTorch modeli RGB 0…255 ve [1,3,H,W] düzeninde girdi bekler.
                images = [torch.from_numpy(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).permute(2, 0, 1)
                          .unsqueeze(0).to(args.device, torch.float32) for img in arrays[:2]]
                padder = InputPadder(images[0].shape, divis_by=32)
                _, flow = net(*padder.pad(*images), iters=args.iters, test_mode=True)
                # RAFT yatay akış, ortak değerlendirme sol referanslı pozitif disparite kullanır.
                pred = -padder.unpad(flow)[0, 0].cpu().numpy() / pair.scale
                if pred.shape != pair.truth.shape:
                    raise RuntimeError(f"Çıktı ızgarası farklı: {ds}/{scene}")
                if any(array_id(a) != signatures[k] for k, a in zip(HASH_KEYS, arrays)):
                    raise RuntimeError(f"Girdi değişti: {ds}/{scene}")
                values = score(pred, pair.truth, mask, THRESHOLDS[ds])
                records.append(dict(dataset=ds, scene=scene, method=MODEL,
                                    width=pair.left.shape[1], height=pair.left.shape[0],
                                    scale=pair.scale, threshold=THRESHOLDS[ds], **signatures, **values))
                print(f"{ds}/{scene} Bad-{THRESHOLDS[ds]} %{values['bad_pct']:.2f}", flush=True)
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "raft_pairs.csv", records)
    meta = dict(checkpoint=args.checkpoint.name, checkpoint_sha256=checksum,
                model="princeton-vl/RAFT-Stereo, standard Scene Flow", device=args.device,
                torch=torch.__version__, fp32=True, width=args.width, iterations=args.iters,
                padding="official InputPadder, symmetric replicate to multiples of 32",
                seed=args.seed, selection=selection, limit_per_dataset=args.limit,
                vendor_core={f.relative_to(args.repo).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
                             for f in sorted((args.repo / "core").rglob("*.py"))})
    (args.out / "raft_run.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def join(out, classical):
    """Tam deneydeki yöntemleri RAFT'ın gerçekten gördüğü girdilerle sınırla."""
    manifests = read_rows(classical / "manifest.csv")
    by_scene = {(r["dataset"], r["scene"]): r for r in manifests}
    if len(by_scene) != len(manifests):
        raise RuntimeError("Ortak manifestoda yinelenen çift var.")
    raft = read_rows(out / "raft_pairs.csv")
    selected = {}
    for r in raft:
        m = by_scene[r["dataset"], r["scene"]]
        if any(r[k] != m[k] for k in (*HASH_KEYS, "height", "width", "threshold", "scale")):
            raise RuntimeError(f"Girdi, referans, ölçek veya maske uyuşmuyor: {r['scene']}")
        if m["case_id"] in selected:
            raise RuntimeError(f"Tekrar eden RAFT çifti: {r['scene']}")
        if r.get("case_id") not in (None, m["case_id"]):
            raise RuntimeError(f"Önceden kayıtlı çift kimliği uyuşmuyor: {r['scene']}")
        r["case_id"] = m["case_id"]
        selected[m["case_id"]] = r
    groups = defaultdict(list)
    method_sets = defaultdict(list)
    for r in read_rows(classical / "pairs.csv"):
        if r["case_id"] in selected:
            rr = selected[r["case_id"]]
            if rr["n_gt"] != r["n_gt"]:
                raise RuntimeError(f"Puanlama paydası farklı: {r['scene']}")
            method_sets[r["case_id"]].append(r["method"])
            groups[r["dataset"], r["method"]].append(r)
    for case_id, r in selected.items():
        if sorted(method_sets[case_id]) != sorted(METHODS):
            raise RuntimeError(f"Eksik veya yinelenen karşılaştırma kolu: {r['scene']}")
        groups[r["dataset"], MODEL].append(r)
    rows = [dict(dataset=ds, method=method, pairs=len(rr), threshold=THRESHOLDS[ds],
                 bad_macro_pct=mean(float(r["bad_pct"]) for r in rr),
                 coverage_macro_pct=mean(float(r["coverage_pct"]) for r in rr))
            for (ds, method), rr in sorted(groups.items())]
    # Kimlik ancak dört dizi, değerlendirme paydası ve yöntem kümesi doğrulandıktan sonra kayda girer.
    write_csv(out / "raft_pairs.csv", raft)
    write_csv(out / "raft_subset_summary.csv", rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--datasets", nargs="+", choices=THRESHOLDS, default=list(THRESHOLDS))
    parser.add_argument("--repo", type=Path, default=LAB/"vendor"/"RAFT-Stereo")
    parser.add_argument("--checkpoint", type=Path, default=LAB/"models"/"raftstereo-sceneflow.pth")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--iters", type=int, default=32)
    parser.add_argument("--width", type=int, default=384)
    parser.add_argument("--limit", type=int, default=3, help="Küme başına çift; 0 tamamı.")
    parser.add_argument("--seed", type=int, default=19631)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--comparison-dir", type=Path, default=DEFAULT_OUT,
                        help="Aynı çalışma ızgarasındaki iki projenin ortak manifestosu.")
    parser.add_argument("--join-only", action="store_true")
    args = parser.parse_args()
    if min(args.threads, args.iters, args.width) < 1 or args.limit < 0:
        parser.error("İş parçacığı, iterasyon ve genişlik pozitif, limit sıfır veya pozitif olmalı.")
    if len(set(args.datasets)) != len(args.datasets):
        parser.error("Veri kümesi yalnız bir kez seçilebilir.")
    if args.join_only:
        join(args.out, args.comparison_dir)
    else:
        if not (args.repo / "core" / "raft_stereo.py").is_file():
            parser.error("RAFT-Stereo kaynak dizinini --repo ile belirtin.")
        if not args.checkpoint.is_file():
            parser.error("Scene Flow ağırlık dosyasını --checkpoint ile belirtin.")
        infer(args)
        if (args.comparison_dir / "manifest.csv").exists() and (args.comparison_dir / "pairs.csv").exists():
            join(args.out, args.comparison_dir)


if __name__ == "__main__":
    main()
