"""Komut satırından sahne, bozulma ve iterasyon bazında karşılaştırmalı deney."""
import argparse
import csv
from pathlib import Path
from time import perf_counter
import cv2
import numpy as np
from data_io import download, load_scene, cloud
from matching import corrupt, disparity, matchers, repair


def demo():
    """Bilinen iki derinlikli, yatay ötelenmiş sentetik sahne (GT sol görünüşte)."""
    rng = np.random.default_rng(9)
    h, w = 150, 320
    texture = rng.integers(0, 256, (h, w+8, 3), dtype=np.uint8)
    texture = cv2.GaussianBlur(texture, (3, 3), 0.7)
    left, right = texture[:, :w].copy(), texture[:, 8:].copy()
    # Ön plan arkadaki dokuyu örter; iki düzlem farklı miktarlarda kayar.
    patch = rng.integers(0, 256, (82, 94, 3), dtype=np.uint8)
    left[34:116, 150:244] = patch
    right[34:116, 134:228] = patch
    gt = np.full((h,w), 8, np.float32)
    gt[34:116, 150:244] = 16
    return left, right, gt, (260, 260, 160, 75, 80, 0), 32


def save_image(path, image):
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise ValueError(path)
    encoded.tofile(path)


def scores(d, gt, region, cal):
    labeled = region & np.isfinite(gt) & (gt >= 0)
    valid = labeled & np.isfinite(d)
    n, k = int(labeled.sum()), int(valid.sum())
    blank = float("nan")
    error = np.abs(d[valid] - gt[valid])
    # Bad2_all, tahminsiz pikselleri de cezalandırır. MAE/RMSE geçerli çiftlerdedir.
    depth_valid = valid & (gt+cal[5] > 0) & (d+cal[5] > 0)
    dz = cal[0]*cal[4]*(1/(gt[depth_valid]+cal[5]) - 1/(d[depth_valid]+cal[5]))
    return dict(n_gt=n, n_valid=k, coverage_pct=100*k/n if n else blank,
                mae_px=np.mean(error) if k else blank,
                rmse_px=np.sqrt(np.mean(error**2)) if k else blank,
                bad2_all_pct=100*(n-k+np.count_nonzero(error>2))/n if n else blank,
                depth_mae_mm=np.mean(np.abs(dz)) if dz.size else blank)


def run_case(scene, pair, kind, level, args, writer):
    left, right, gt, cal, count = pair
    h,w = gt.shape
    if count >= w-5:
        raise ValueError("Disparite aralığı görüntü için çok büyük.")
    a, b = np.zeros((h,w), bool), np.zeros((h,w), bool)
    if kind != "clean":
        a[h//4:3*h//4, w//3:2*w//3] = True
        if args.views == "both":
            b[h//5:3*h//5, w//2:4*w//5] = True
    rng = np.random.default_rng(args.seed)
    raw = (corrupt(left,kind,level,a,rng), corrupt(right,kind,level,b,rng))
    l, r = raw
    ml, mr = matchers(count)
    key = f"{scene}/{args.views}_{kind}_{level:g}_seed{args.seed}"
    folder = args.out/key
    folder.mkdir(parents=True, exist_ok=True)
    for file, img in [("input_left",l), ("input_right",r), ("damage_left",a.astype(np.uint8)*255)]:
        save_image(folder/f"{file}.png",img)
    total = 0.0
    start = perf_counter()
    d = disparity(ml, l, r)
    total += perf_counter()-start
    maps = [d]
    last_updates = 0
    timing = [(total,0)]
    for step in range(args.iterations):
        start = perf_counter()
        rev = disparity(mr, r, l)
        # İki yön aynı turdaki tahminlerden hesaplanır; donör daima ilk gözlemdir.
        nl, use_l = repair(l, raw[1], d, rev, a, b)
        nr, use_r = repair(r, raw[0], rev, d, b, a)
        last_updates = int(use_l.sum()+use_r.sum())
        l,r = nl,nr
        d = disparity(ml,l,r)
        total += perf_counter()-start
        timing.append((total,last_updates))
        maps.append(d)
        save_image(folder/f"transfer_left_{step+1}.png",use_l.astype(np.uint8)*255)
    common = np.isfinite(maps[0]) & np.isfinite(maps[-1])
    for step, (pred,(seconds,updates)) in enumerate(zip(maps,timing)):
        for label, region in [("all",np.ones_like(a)), ("damaged_left",a), ("common_first_last",common)]:
            row = dict(scene=scene,kind=kind,level=level,views=args.views,seed=args.seed,
                       iteration=step,region=label,seconds=round(seconds,6),transferred=updates)
            writer.writerow({**row, **scores(pred,gt,region,cal)})
        np.save(folder/f"disp_{step}.npy",pred)
    save_image(folder/"restored_left.png",l)
    for name,pred in [("baseline",maps[0]), ("iterative",maps[-1]), ("reference",gt)]:
        finite = np.isfinite(pred)
        intensity = (np.clip(np.where(finite,pred,0)/count,0,1)*255).astype(np.uint8)
        vis = cv2.applyColorMap(intensity,cv2.COLORMAP_TURBO)
        vis[~finite] = 0
        save_image(folder/f"{name}.png",vis)
        if args.ply:
            cloud(folder/f"{name}.ply",pred,raw[0],cal)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--demo",action="store_true")
    p.add_argument("--download",action="store_true")
    p.add_argument("--data",type=Path,default=Path("data"))
    p.add_argument("--scenes",nargs="+",default=["Adirondack","Recycle","Playtable"])
    p.add_argument("--out",type=Path,default=Path("results"))
    p.add_argument("--scale",type=float,default=0.25)
    p.add_argument("--iterations",type=int,default=2)
    p.add_argument("--views",choices=["left","both"],default="left")
    p.add_argument("--seed",type=int,default=42)
    p.add_argument("--ply",action="store_true")
    args = p.parse_args()
    if not (0 < args.scale <= 1 and args.iterations >= 1):
        p.error("0 < scale <= 1 ve iterations >= 1 gerekli.")
    cv2.setNumThreads(1)
    args.out.mkdir(parents=True,exist_ok=True)
    scenes = ["synthetic"] if args.demo else args.scenes
    for scene in scenes:
        if args.demo:
            pair = demo()
        else:
            folder = download(args.data,scene) if args.download else args.data/scene
            pair = load_scene(folder,args.scale)
        # Parametreleri farklı deneyler ayrı köklerde tutulur; CSV her sahnede tek seferde yenilenir.
        scale = "native" if args.demo else f"scale{args.scale:g}"
        root = args.out
        args.out = root / f"{scale}_iter{args.iterations}"
        dest = args.out/scene
        dest.mkdir(parents=True,exist_ok=True)
        cols = ["scene","kind","level","views","seed","iteration","region","seconds","transferred",
                "n_gt","n_valid","coverage_pct","mae_px","rmse_px","bad2_all_pct","depth_mae_mm"]
        csv_path = dest/f"metrics_{args.views}_seed{args.seed}.csv"
        with csv_path.with_suffix(".tmp").open("w",encoding="utf-8",newline="") as handle:
            writer = csv.DictWriter(handle,fieldnames=cols)
            writer.writeheader()
            for kind,level in [("clean",0),("noise",15),("noise",35),("blur",1.2),("blur",2.5)]:
                run_case(scene,pair,kind,level,args,writer)
        csv_path.with_suffix(".tmp").replace(csv_path)
        args.out = root
        print(csv_path)


if __name__ == "__main__":
    main()
