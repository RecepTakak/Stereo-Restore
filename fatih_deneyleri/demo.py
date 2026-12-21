"""Bir etiketli stereo çifti ve yöntemlerin hata haritalarını çevrimdışı HTML olarak gösterir."""
import argparse
import base64
import html
import json
from pathlib import Path
import webbrowser

import cv2
import numpy as np

from .stereo_data import DEFAULT_DATA, THRESHOLDS, load_scene, make_condition, scene_seed
from .stereo_methods import StereoExperiment, experiment_methods, predict_method


def image_url(image):
    """PNG'yi HTML içine gömer. Böylece dosya tek başına ve internetsiz açılır."""
    ok, data = cv2.imencode(".png", image)
    if not ok:
        raise RuntimeError("Görüntü PNG biçimine dönüştürülemedi.")
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def disparity_view(values, maximum):
    """Bütün yöntemlerde aynı renk ölçeği kullanılır. Geçersiz tahminler siyahtır."""
    finite = np.isfinite(values)
    safe = np.where(finite, values, 0)
    level = np.uint8(np.clip(255 * safe / max(maximum, 1), 0, 255))
    colors = cv2.applyColorMap(level, cv2.COLORMAP_TURBO)
    colors[~finite] = 0
    return colors


def explain(prediction, truth, known, roi, threshold, upper):
    """Aynı referans maskesiyle doğru, yanlış ve boş tahminleri renklendirir."""
    valid = known & np.isfinite(prediction)
    correct = valid & (np.abs(prediction - truth) <= threshold)
    error = np.zeros((*known.shape, 3), dtype=np.uint8)
    # BGR kanal sırası: doğru yeşil, yanlış turuncu, boş tahmin mor, etiketsiz siyah.
    error[known] = (171, 58, 131)
    error[valid] = (32, 99, 237)
    error[correct] = (103, 153, 30)

    def rate(event, area):
        return f"%{100 * event[area].mean():.2f}" if area.any() else "—"

    return {
        "disp": image_url(disparity_view(prediction, upper)),
        "error": image_url(error),
        "bad": rate(~correct, known),
        "roi": rate(~correct, (known & roi)) if roi is not None else "—",
        "coverage": rate(valid, known),
    }


def build(args):
    p = load_scene(args.data, args.dataset, args.scene, max_width=args.width)
    seed = scene_seed(args.seed, args.dataset, args.scene)
    left, right, roi = make_condition(p.left, p.right, args.condition, scene_seed=seed)
    model = StereoExperiment(left, right, p.count)
    known = np.isfinite(p.truth) & (p.truth > 0) & (p.truth < 5000)
    if not known.any():
        raise ValueError("Gösterilecek geçerli referans pikseli bulunamadı.")
    upper = float(np.percentile(p.truth[known], 99))
    threshold = THRESHOLDS[args.dataset]
    methods = experiment_methods(args.profile, args.rounds)
    records = {}
    for name in methods:
        # Çalışma görüntüsü küçültüldüğü için tahmini özgün piksel ölçeğine geri al.
        result = predict_method(model, name)
        prediction = result / p.scale
        records[name] = explain(prediction, p.truth, known, roi, threshold, upper)
    original = np.asarray(left).copy()
    if original.ndim == 2:
        original = cv2.cvtColor(original, cv2.COLOR_GRAY2BGR)
    if roi is not None and np.any(roi) and not np.all(roi):
        contours, _ = cv2.findContours(roi.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(original, contours, -1, (0, 210, 255), 1)
    sigma, _ = model.blur_estimates()
    blur_map = cv2.applyColorMap(np.uint8(255 * np.clip(sigma / 2.5, 0, 1)), cv2.COLORMAP_MAGMA)
    blur_map[sigma == 0] = 0
    info = model.diagnostics()
    decision = "kabul edildi" if info["exposure_accepted"] else "uygulanmadı"
    title = html.escape(f"{args.dataset} / {args.scene} / {args.condition}")
    options = "".join(f"<option>{html.escape(m)}</option>" for m in methods)
    rows = "".join(f"<tr><th>{html.escape(m)}</th><td>{r['bad']}</td><td>{r['roi']}</td>"
                   f"<td>{r['coverage']}</td></tr>" for m, r in records.items())
    assets = json.dumps(records)
    return f"""<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Stereo deney sonucu</title><style>
body{{margin:2rem auto;max-width:960px;padding:0 1rem;font:16px/1.5 system-ui;color:#182b37}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px}}
figure{{margin:0}} img{{width:100%;height:auto;background:#151515}} figcaption{{font-weight:600}}
select,th,td{{padding:.4rem}} table{{border-collapse:collapse}} td,th{{text-align:right;border-bottom:1px solid #ddd}} th:first-child{{text-align:left}}
</style><h1>Stereo eşleştirme deneyi</h1><p>{title} · {left.shape[1]} × {left.shape[0]} çalışma pikseli</p>
<div class="grid"><figure><figcaption>Sol girdi</figcaption><img src="{image_url(original)}"></figure>
<figure><figcaption>Sağ girdi</figcaption><img src="{image_url(right)}"></figure>
<figure><figcaption>Referans disparite</figcaption><img src="{image_url(disparity_view(np.where(known,p.truth,np.nan),upper))}"></figure></div>
<details><summary>Sol görüntüde kestirilen bulanıklığı ve iki kameranın pozlama farkını incele</summary>
<img style="max-width:460px" src="{image_url(blur_map)}"><p>Siyah bölgelerde aktarımı destekleyen pozitif kestirim yoktur. Renk açıldıkça kestirilen bağıl bulanıklık artar (0,8 / 1,5 / 2,5 çalışma pikseli).
Pozlama düzeltmesi {decision}. Sağ görüntüyü sola eşleyen kazanç {info['exposure_gain']:.3f}, ofset {info['exposure_offset']:.2f} gri düzeyidir.</p></details>
<h2>Yöntemin etkisi</h2><label>Yöntem <select id="method">{options}</select></label>
<div class="grid"><figure><figcaption>Tahmin</figcaption><img id="disp"></figure><figure><figcaption>Hata haritası</figcaption><img id="error"></figure></div>
<p>Hata haritasında yeşil doğru tahmini, turuncu {threshold} özgün pikseli aşan hatayı, mor eksik tahmini, siyah referansı bulunmayan pikselleri gösterir. Disparite renk ölçeği tüm yöntemlerde 0–{upper:.1f} özgün pikseldir.</p>
<table><thead><tr><th>Yöntem</th><th>Bad-{threshold}</th><th>Bölge Bad-{threshold}</th><th>Kapsama</th></tr></thead><tbody>{rows}</tbody></table>
<p>Eksik tahmin Bad-{threshold} hesabında hatadır. Yerel bozulmanın sınırı sol girdide sarıyla işaretlidir.</p>
<script>const records={assets};const picker=document.getElementById('method');function show(){{const r=records[picker.value];for(const k of ['disp','error'])document.getElementById(k).src=r[k];}}picker.onchange=show;show();</script></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA, help="Veri kökü; STEREO_DATA_DIR ayarını geçersiz kılar")
    parser.add_argument("--dataset", default="middlebury2014")
    parser.add_argument("--scene", default="Adirondack")
    parser.add_argument("--condition", choices=("clean", "blur", "contrast", "noise", "exposure", "mixed"), default="blur")
    parser.add_argument("--width", type=int, default=384)
    parser.add_argument("--seed", type=int, default=19631)
    parser.add_argument("--profile", choices=("final", "all"), default="final",
                        help="final: seçilmiş beş yöntem; all: tüm adaylar")
    parser.add_argument("--rounds", type=int, help="Yalnız all profilinde aktarım tur sayısı")
    parser.add_argument("--out", type=Path, help="Yeni HTML dosyasının yolu")
    parser.add_argument("--open", action="store_true", help="Sonucu varsayılan tarayıcıda aç.")
    args = parser.parse_args()
    try:
        experiment_methods(args.profile, args.rounds)
    except ValueError as error:
        parser.error(str(error))
    results = Path(__file__).resolve().parent / "results"
    if args.out is None:
        directory = "ilk_bes" if args.profile == "final" else "tum_adaylar_yeniden"
        args.out = results / directory / "gorsel_ornek.html"
    if args.out.resolve() == (results / "gorsel_ornek.html").resolve():
        parser.error("Bu yol kaydedilmiş geniş tarama örneğine ait; yeni bir --out yolu seçin.")
    cv2.setNumThreads(1)
    page = build(args)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(page, encoding="utf-8")
    print(args.out.resolve())
    if args.open:
        webbrowser.open(args.out.resolve().as_uri())


if __name__ == "__main__":
    main()
