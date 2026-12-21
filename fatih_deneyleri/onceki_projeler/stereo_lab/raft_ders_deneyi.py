"""Sabit RAFT-Stereo önünde öğrenilen kontrast ve filtre düzeltmesini KITTI'de sına."""
import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from benchmark import degrade, region_of_interest
from methods import predict
from paper_benchmark import measurements, summarize, write_csv
from paper_data import list_scenes, load_pair

ROOT = Path(__file__).resolve().parent
CASES = ("clean", "low_contrast", "blur")


def candidates(image, device):
    # Histogramı yalnız parlaklık kanalında düzeltmek renk kanallarının dengesini korur.
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    lab[:, :, 0] = cv2.createCLAHE(2.0, (8, 8)).apply(lab[:, :, 0])
    equalized = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
    smooth = cv2.GaussianBlur(image, (0, 0), 1.2)
    # Yumuşatmayla kaybolan ayrıntının bir bölümünü eklemek kenarı keskinleştirir.
    sharp = cv2.addWeighted(image, 1.7, smooth, -0.7, 0)
    views = np.stack([x[:, :, ::-1] for x in (image, equalized, smooth, sharp)])
    return torch.from_numpy(views).permute(0, 3, 1, 2).to(device, torch.float32) / 255


class FilterAdapter(nn.Module):
    def __init__(self):
        super().__init__()
        # Her piksel için CLAHE, yumuşatma ve keskinleştirme katkılarını kestir.
        self.net = nn.Sequential(nn.Conv2d(12, 12, 3, padding=1), nn.ReLU(), nn.Conv2d(12, 3, 1))
        # İlk tahmin ham görüntüdür. Sonraki değişiklikleri disparite hatası belirler.
        nn.init.zeros_(self.net[-1].weight)
        nn.init.zeros_(self.net[-1].bias)

    def forward(self, views):
        diff = views[1:] - views[:1]
        features = torch.cat([views[:1], diff]).reshape(1, 12, *views.shape[-2:])
        gain = self.net(features).tanh()[0, :, None]
        return (views[0] + (gain * diff).sum(0)).clamp(0, 1)[None]


def load_raft(repo, checkpoint, device):
    sys.path.insert(0, str(repo.resolve()))
    from core.raft_stereo import RAFTStereo
    # Bunlar Princeton'ın standart Scene Flow ağırlıklarıyla eşleşen mimari ayarlarıdır.
    args = SimpleNamespace(hidden_dims=[128, 128, 128], context_norm="batch",
                           n_gru_layers=3, n_downsample=2, shared_backbone=False,
                           slow_fast_gru=False, corr_levels=4, corr_radius=4,
                           corr_implementation="reg", mixed_precision=False)
    net = RAFTStereo(args)
    weights = torch.load(checkpoint, map_location="cpu", weights_only=True)
    net.load_state_dict({k.removeprefix("module."): v for k, v in weights.items()}, strict=True)
    return net.to(device).eval().requires_grad_(False)


def disparity(net, left, right, iterations):
    # Ağ 32'nin katı boyutlar kullanır. Sağ ve alt dolguyu çıktıdan geri çıkar.
    h, w = left.shape[-2:]
    pad = (0, -w % 32, 0, -h % 32)
    inputs = [F.pad(x * 255, pad, mode="replicate") for x in (left, right)]
    _, flow = net(*inputs, iters=iterations, test_mode=True)
    # RAFT sağa doğru akış döndürür. Sol referanslı disparite bu akışın ters işaretlisidir.
    return -flow[0, 0, :h, :w]


def prepare(left, right, case, scale):
    # Bozulma önce özgün çözünürlükte yalnız sol bölgeye uygulanır. Sağ görüntü referanstır.
    altered = degrade(left, case, region_of_interest(left.shape), seed=0)
    h, w = left.shape[:2]
    size = (round(w * scale), round(h * scale))
    return tuple(cv2.resize(x, size, interpolation=cv2.INTER_AREA) for x in (altered, right))


def train_step(model, raft, opt, data, scene, case, rng, args, device):
    left, right, gt, _ = load_pair(data, "kitti2012", scene)
    a, b = prepare(left, right, case, args.scale)
    h, w = a.shape[:2]
    # Seyrek LiDAR etiketlerini ortalama almadan örnekle. Disparite yatay ölçekle değişir.
    target = cv2.resize(gt, (w, h), interpolation=cv2.INTER_NEAREST_EXACT) * (w / gt.shape[1])
    ch, cw = min(args.crop[0], h), min(args.crop[1], w)
    y, x = rng.randrange(h-ch+1), rng.randrange(w-cw+1)
    box = np.s_[y:y+ch, x:x+cw]
    labels = torch.as_tensor(target[box].copy(), device=device)
    # Eşleşen sağ koordinatı kırpılan yamanın dışındaysa bu pikseli eğitim kaybından çıkar.
    valid = torch.isfinite(labels) & (labels > 0) & (labels <= torch.arange(cw, device=device))
    if not valid.any():
        return None
    # CLAHE ızgarasını ve bulanıklığı testteki gibi tüm karede hesaplayıp sonra yamayı kes.
    inputs = [model(candidates(img, device)[:, :, y:y+ch, x:x+cw]) for img in (a, b)]
    opt.zero_grad(set_to_none=True)
    # RAFT ağırlıkları sabittir. Gradyan, RAFT'ın girdisinden küçük ağa geri akar.
    pred = disparity(raft, *inputs, args.iters)
    loss = F.smooth_l1_loss(pred[valid], labels[valid])
    if not torch.isfinite(loss):
        raise ValueError("Eğitim kaybı sonlu değil.")
    loss.backward()
    nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
    opt.step()
    return loss.item()


@torch.no_grad()
def evaluate(model, raft, data, dataset, ids, args, device, compare):
    rows = []
    for scene in ids:
        left, right, gt, count = load_pair(data, dataset, scene)
        h, w = gt.shape
        for case in CASES:
            a, b = prepare(left, right, case, args.scale)
            sf = a.shape[1] / w
            views = [candidates(x, device) for x in (a, b)]
            maps = {"raft_adapter": disparity(raft, *(model(v) for v in views), args.iters).cpu().numpy()}
            if compare:
                maps["raft_raw"] = disparity(raft, *(v[:1] for v in views), args.iters).cpu().numpy()
                # Sabit ön işlemler küçük ağın getirisini tek başına filtrenin etkisiyle kıyaslar.
                for channel, name in enumerate(("raft_clahe", "raft_gaussian", "raft_unsharp"), start=1):
                    fixed = [v[channel:channel+1] for v in views]
                    maps[name] = disparity(raft, *fixed, args.iters).cpu().numpy()
                # SGBM arama aralığı çalışma ölçeğinde 16'nın katı olmalı.
                search = max(16, 16 * int(np.ceil(count * sf / 16)))
                maps["sgbm"] = predict(a, b, search, "sgbm")
                maps["adaptive_sgbm"] = predict(a, b, search, "adaptive_sgbm")
            for method, small in maps.items():
                # Her üç yöntemin çıktısını aynı örnekleme ile özgün piksel birimine geri getir.
                native = cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST_EXACT) / sf
                for region, box in (("all", np.s_[:,:]), ("roi", region_of_interest(gt.shape))):
                    if not np.any((gt[box] > 0) & (gt[box] < 5000)):
                        continue
                    rows.append(dict(scene=scene, case=case, region=region, method=method,
                                     **measurements(native[box], gt[box], 3)))
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, default=ROOT / "vendor/RAFT-Stereo")
    p.add_argument("--checkpoint", type=Path, required=True)
    p.add_argument("--data", type=Path, default=ROOT / "datasets")
    p.add_argument("--out", type=Path, required=True, help="Yeni deney klasörü")
    p.add_argument("--device", choices=["cpu", "cuda"], default="cuda")
    p.add_argument("--steps", type=int, default=300)
    p.add_argument("--val-every", type=int, default=100)
    p.add_argument("--crop", nargs=2, type=int, default=(128, 256), metavar=("H", "W"))
    p.add_argument("--iters", type=int, default=4)
    p.add_argument("--scale", type=float, default=0.5)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--pilot", type=int, default=0, help="Her bölümden en çok bu kadar çift kullan")
    args = p.parse_args()
    if not (0 < args.scale <= 1 and min(*args.crop, args.steps, args.iters, args.val_every) > 0
            and min(args.crop) >= 64 and args.pilot >= 0):
        p.error("Boyut, ölçek veya adım sayısı geçersiz.")
    if args.device == "cuda" and not torch.cuda.is_available():
        p.error("CUDA destekli PyTorch gerekli. Küçük bir işlev kontrolü için --device cpu kullanın.")
    device = torch.device(args.device)
    rng = random.Random(args.seed)
    torch.manual_seed(args.seed)
    cv2.setNumThreads(1)
    raft = load_raft(args.repo, args.checkpoint, device)
    head = FilterAdapter().to(device)
    opt = torch.optim.Adam(head.parameters(), lr=0.001)
    # Bölmeyi bozulma üretmeden yap. Bir çiftin temiz ve bozuk sürümleri birlikte kalır.
    ids = list_scenes(args.data, "kitti2012")
    rng.shuffle(ids)
    train, val = ids[:160], ids[160:]
    test = list_scenes(args.data, "kitti2015")
    if args.pilot:
        train, val, test = (s[:args.pilot] for s in (train, val, test))
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out/"run.json").write_text(json.dumps(dict(args=vars(args), train=train, val=val, test=test),
                                     default=str, indent=2), encoding="utf-8")
    # 0. adım ham RAFT'a eşittir. Doğrulama iyileşmezse bu başlangıç korunur.
    best, history = float("inf"), []
    for step in range(args.steps + 1):
        if step:
            for attempt in range(30):
                loss = train_step(head, raft, opt, args.data, rng.choice(train), rng.choice(CASES),
                                  rng, args, device)
                if loss is not None:
                    break
            else:
                raise ValueError("Geçerli eğitim pikseli bulunamadı.")
        if step % args.val_every == 0 or step == args.steps:
            rows = evaluate(head, raft, args.data, "kitti2012", val, args, device, False)
            whole = [r for r in rows if r["region"] == "all"]
            score = summarize(whole)["bad_gt_macro_pct"]
            history.append(dict(step=step, val_bad3=score))
            write_csv(args.out/"validation.csv", history)
            if score < best:
                best = score
                torch.save(head.state_dict(), args.out/"adapter_best.pt")
            print(f"Adım {step}, doğrulama Bad-3: %{score:.3f}", flush=True)
    # Test etiketlerine ilk erişim, doğrulamayla en iyi ağırlığı seçtikten sonra olur.
    head.load_state_dict(torch.load(args.out/"adapter_best.pt", weights_only=True, map_location=device))
    rows = evaluate(head, raft, args.data, "kitti2015", test, args, device, True)
    write_csv(args.out/"test_pairs.csv", rows)
    groups = defaultdict(list)
    for row in rows:
        groups[row["case"], row["region"], row["method"]].append(row)
    totals = [dict(case=c, region=r, method=m, **summarize(group)) for (c,r,m),group in groups.items()]
    write_csv(args.out/"test_summary.csv", totals)


if __name__ == "__main__":
    main()
