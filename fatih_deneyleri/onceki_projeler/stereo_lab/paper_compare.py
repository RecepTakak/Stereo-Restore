"""Tamamlanan stereo deneylerini yayın tablolarıyla karşılaştırıp Türkçe rapor üretir."""
import argparse
import csv
import os
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
# Veri kümesi, etiketli çift sayısı, makaledeki mutlak hata eşiği ve iki yayın skoru.
# Son iki sayı Bartolomei ve arkadaşlarının Tablo 2'sindeki All sütunlarından gelir.
PROTOCOL = {
    "middlebury2014": ("Middlebury 2014 H", 15, 2, 6.96, 11.15),
    "middlebury2021": ("Middlebury 2021", 24, 2, 7.97, 12.05),
    "eth3d": ("ETH3D", 27, 1, 1.66, 2.59),
    "kitti2012": ("KITTI 2012", 194, 3, 3.90, 4.80),
    "kitti2015": ("KITTI 2015", 200, 3, 3.93, 5.44),
}
STEREO = "https://openaccess.thecvf.com/content/CVPR2025/papers/Bartolomei_Stereo_Anywhere_Robust_Zero-Shot_Deep_Stereo_Matching_Even_Where_Either_CVPR_2025_paper.pdf#page=6"
FOUNDATION = "https://openaccess.thecvf.com/content/CVPR2025/papers/Wen_FoundationStereo_Zero-Shot_Stereo_Matching_CVPR_2025_paper.pdf#page=6"
FAST = "https://openaccess.thecvf.com/content/CVPR2026/papers/Wen_Fast-FoundationStereo_Real-Time_Zero-Shot_Stereo_Matching_CVPR_2026_paper.pdf#page=8"
CODE = "https://github.com/bartn8/stereoanywhere/tree/c4aa114b8e4dbba97c41663efb80df95875eeb95"


def read_csv(path):
    # Excel uyumu için kullanılan UTF-8 işaretini okuyucu sütun adından kaldırır.
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def compare(dataset, directory):
    name, expected, threshold, paper, raft = PROTOCOL[dataset]
    pair_path = directory / f"{dataset}_pairs.csv"
    summary_path = directory / f"{dataset}_summary.csv"
    if not summary_path.exists() and not pair_path.exists():
        return []
    if not (summary_path.exists() and pair_path.exists()):
        raise ValueError(f"{name} için çift ve özet CSV dosyalarının ikisi de gerekli.")
    # Sahneleri dosyadaki satır sırasına göre eşlemek yanlış eşleşmeye yol açabilir.
    # Her yöntem için sahne adıyla erişilen, referans ve hatalı piksel sayıları tut.
    pairs = defaultdict(dict)
    for row in read_csv(pair_path):
        scene = row["scene"]
        method_rows = pairs[row["method"]]
        if row["dataset"] != dataset or scene in method_rows or int(row["threshold_px"]) != threshold:
            raise ValueError(f"{pair_path}: veri kümesi, sahne veya hata eşiği tutarsız.")
        method_rows[scene] = int(row["n_gt"]), int(row["n_bad_gt"])
    base = pairs.get("sgbm", {})
    if len(base) != expected:
        raise ValueError(f"{name}: SGBM için {expected} çift bekleniyordu, {len(base)} bulundu.")
    summaries = [row for row in read_csv(summary_path) if row["split"] == "all"]
    if sorted(row["method"] for row in summaries) != sorted(pairs):
        raise ValueError(f"{summary_path}: özet ve çift dosyalarındaki yöntemler uyuşmuyor.")
    baseline = next(float(row["bad_gt_macro_pct"]) for row in summaries if row["method"] == "sgbm")
    results = []
    for row in summaries:
        method = row["method"]
        data = pairs[method]
        if int(row["pairs"]) != expected or data.keys() != base.keys() or row["dataset"] != dataset:
            raise ValueError(f"{name}/{method}: SGBM ile aynı sahnelerde ölçüm gerekli.")
        differences = []
        for scene, (valid, bad) in data.items():
            # Referans piksel maskesi sabitse hatalı piksel sayılarının farkı kazananı verir.
            if valid != base[scene][0] or valid <= 0:
                raise ValueError(f"{scene} için karşılaştırılabilir bir referans maskesi gerekli.")
            differences.append(bad - base[scene][1])
        bad = float(row["bad_gt_macro_pct"])
        results.append(dict(dataset=dataset, method=method, pairs=expected, threshold_px=threshold,
                            bad_macro_pct=bad, delta_sgbm_pp=bad - baseline,
                            coverage_macro_pct=float(row["coverage_macro_pct"]),
                            wins=sum(d < 0 for d in differences), ties=differences.count(0),
                            losses=sum(d > 0 for d in differences), stereo_anywhere_pct=paper,
                            delta_stereo_anywhere_pp=bad-paper, raft_stereo_pct=raft,
                            noc_bad2_macro_pct=row.get("noc_bad2_macro_pct", ""),
                            noc_bad2_pooled_pct=row.get("noc_bad2_pooled_pct", ""),
                            noc_coverage_macro_pct=row.get("noc_coverage_macro_pct", ""),
                            d1_macro_pct=row["d1_macro_pct"] if dataset.startswith("kitti") else "",
                            d1_pooled_pct=row["d1_pooled_pct"] if dataset.startswith("kitti") else ""))
    return sorted(results, key=lambda row: row["bad_macro_pct"])


def fmt(value):
    number = float(value)
    # İki basamakta sıfıra yuvarlanan küçük etkilerde yön bilgisini koru.
    if 0 < abs(number) < .005:
        return f"{number:.4f}".replace(".", ",")
    return f"{number:.2f}".replace(".", ",")


def report(groups):
    lines = ["# Aynı stereo çiftlerinde SGBM ve yayın sonuçları", "",
             "Araştırma sorumuz, aynı sahnenin iki görüntüsüne uygulanan işlem değiştiğinde "
             "yanlış veya eksik disparite tahminlerinin azalıp azalmadığıdır. Bu deney veri "
             "kümesindeki görüntü çiftlerini kullanır. Kod ek bulanıklık veya kontrast bozulması uygulamaz. "
             "Ders yöntemleri ve SGBM bu bilgisayarda çalıştırıldı. Öğrenilmiş modellerin değerleri yayınlardan alındı.", "",
             "| Veri kümesi | Hedef çift | Ölçülen çift | Yöntem sayısı |",
             "|---|---:|---:|---:|"]
    for ds, (name, expected, *_) in PROTOCOL.items():
        rows = groups[ds]
        lines.append(f"| {name} | {expected} | {rows[0]['pairs'] if rows else 'Henüz ölçülmedi'} | {len(rows)} |")
    lines += ["", "## Hata yüzdesi nasıl okunur?", "",
              "Disparite bir noktanın sol ve sağ görüntülerdeki yatay konum farkıdır. "
              "Referans 20 piksel, tahmin 23 piksel ise mutlak hata 3 pikseldir. "
              "Bu örnek ETH3D'nin 1 piksellik eşiğini aşar. KITTI Bad-3 hesabında tam 3 piksel eşik içinde kalır.", "",
              "All sütunu örtülme durumuna bakmadan geçerli etiketi olan pikselleri içerir. "
              "Önce her çiftin hatalı piksel yüzdesini hesaplıyoruz. Ardından her çifte eşit ağırlık veriyoruz. "
              "SGBM eşleşme bulamazsa o pikseli hata sayıyoruz. Kapsama, etiketli piksellerin yüzde kaçına sonlu tahmin "
              "verildiğini gösterir. Yazarların kodu yoğun tahminlerle çalışır, eksik SGBM çıktıları için bir ceza tanımlamaz. "
              "Bu nedenle yayınla fark hem yanlış eşleşmeleri hem de eksik tahminleri yansıtır. "
              f"[Değerlendirme kodu]({CODE}) · [Tablo 2]({STEREO})", "",
              "Aşağıdaki farkların birimi yüzde puandır. Negatif fark, yöntemin aynı çiftlerde ham "
              "SGBM'den daha az hata verdiğini gösterir.", ""]
    lines += ["## Stereo Anywhere neden daha düşük hata veriyor?", "",
              "Stereo Anywhere, Scene Flow üzerinde önceden eğitilmiş RAFT-Stereo ile başlar. "
              "Yazarlar tek görüntüden derinlik ipuçları çıkaran Depth Anything V2 Large modelini "
              "ikinci bir bilgi kaynağı olarak ekler. Bu kolun ağırlıkları sabit kalırken "
              "stereo ağının eğitilebilir bileşenleri yaklaşık 39 bin sentetik çift içeren Scene Flow "
              "üzerinde tek A100 GPU ile üç epok eğitilir. Tablo 2'deki gerçek veri kümeleri bu aşamanın "
              f"ardından ek eğitim yapılmadan ölçülür. [Makale, §5.1–5.4]({STEREO})", "",
              "KITTI 2015'te yayının kendi başlangıç modeli RAFT-Stereo %5,44, son modeli %3,93 Bad-3 "
              "verir. Yazarların eklediği bileşenler ve eğitim birlikte 1,51 yüzde puan kazandırır. "
              "Projede başlangıç yöntemi OpenCV SGBM'dir. Burada öğrenilmiş ağırlık yoktur. Filtreleme ve "
              "güvenilir eşleşme seçiminin etkisini aynı SGBM ayarlarında ölçeriz. İki başlangıç "
              "yönteminin farklı olması, makale ile proje arasındaki toplam farkı yalnız ön işleme "
              f"veya yazılan kod miktarıyla açıklamayı engeller. [Tablo 2]({STEREO})", ""]
    lines += ["## Ön işlemler hangi kümelerde işe yaradı?", "",
              "Aşağıda ham SGBM'nin hatası ve her değişikliğin bu hataya etkisi yer alıyor. "
              "Örneğin −1,45 puan, sahne ortalamasında her 100 etiketli pikselde yaklaşık 1,45 daha az "
              "hatalı veya eksik tahmin anlamına gelir.", "",
              "| Küme | Ham SGBM (%) | Bilateral (puan) | CLAHE (puan) | Karşıdan doku aktarımı (puan) | En düşük hatalı yerel yöntem |",
              "|---|---:|---:|---:|---:|---|"]
    for ds, rows in groups.items():
        if not rows:
            continue
        by_method = {row["method"]: row for row in rows}
        def delta(key):
            return fmt(by_method[key]["delta_sgbm_pp"]) if key in by_method else "—"
        lines.append(f"| {PROTOCOL[ds][0]} | {fmt(by_method['sgbm']['bad_macro_pct'])} | "
                     f"{delta('bilateral_sgbm')} | {delta('clahe_sgbm')} | {delta('transfer_sgbm')} | "
                     f"`{rows[0]['method']}` (%{fmt(rows[0]['bad_macro_pct'])}) |")
    lines += ["", "Doku aktarımı, diğer kamerada aynı yüzeye karşılık geldiği tahmin edilen yamadan "
              "ayrıntı alır. Bu tabloda özgün çiftler kullanıldığı için, bulanık bölgeyi onarma "
              "hipotezini ayrıca aynı sahnenin temiz ve kontrollü bozulmuş sürümlerinde incelemek gerekir. "
              "[Ders deneyleri](dersten_stereoya.md)", ""]
    for ds, rows in groups.items():
        if not rows:
            continue
        name, expected, threshold, paper, raft = PROTOCOL[ds]
        first = rows[0]
        baseline = next(row for row in rows if row["method"] == "sgbm")
        lines += [f"## {name} · {expected} çift", "",
                  f"Bu kümede en düşük Bad-{threshold} %{fmt(first['bad_macro_pct'])} ile "
                  f"`{first['method']}` yönteminde ölçüldü. Ham SGBM %{fmt(baseline['bad_macro_pct'])} "
                  f"hata verdi. Aynı All sütununda Stereo Anywhere %{fmt(paper)}, RAFT-Stereo %{fmt(raft)} "
                  f"hata bildiriyor. [Tablo 2]({STEREO})", "",
                  "| Yöntem | Bad (%) ↓ | SGBM ile fark (puan) | Kapsama (%) | Daha iyi / eşit / daha kötü çift |",
                  "|---|---:|---:|---:|---:|"]
        for row in rows:
            lines.append(f"| `{row['method']}` | {fmt(row['bad_macro_pct'])} | {fmt(row['delta_sgbm_pp'])} | "
                         f"{fmt(row['coverage_macro_pct'])} | {row['wins']} / {row['ties']} / {row['losses']} |")
        # Eksik tahminler ayrık bir hata türüdür. İki oran da aynı etiketli payda ve
        # sahne ağırlıklarıyla hesaplandığından aradaki fark yanlış bulunan kısımdır.
        missing = 100 - baseline["coverage_macro_pct"]
        lines.extend(["", f"Ham SGBM'nin %{fmt(baseline['bad_macro_pct'])} hatasının "
                       f"{fmt(missing)} puanı eşleşme bulunamayan, "
                       f"{fmt(baseline['bad_macro_pct'] - missing)} puanı ise eşleşme bulunup "
                       f"{threshold} piksel eşiği aşılan yerlerden geliyor.", ""])
    lines += ["## FoundationStereo ve Fast-FoundationStereo ile karşılaştırma", "",
              "| Yayın ve model | Middlebury H BP-2 (%) | ETH3D BP-1 (%) | KITTI 2012 D1 (%) | KITTI 2015 D1 (%) |",
              "|---|---:|---:|---:|---:|",
              "| FoundationStereo, karma eğitim | 1,10 | 0,50 | 2,30 | 2,80 |",
              "| Fast-FoundationStereo, sözde etiketli eğitim | 2,20 | 1,22 | 2,35 | 3,25 |", "",
              f"Middlebury için Wen ve arkadaşları yarı çözünürlük ve örtülmeyen bölgeleri kullanıyor. "
              "KITTI'de D1, mutlak hatanın hem 3 pikseli hem referansın %5'ini aşmasını gerektirir. "
              "Örneğin referans 100 pikselken 4 piksellik hata Bad-3'e girer ve D1 eşiğinin altında kalır. "
              f"[FoundationStereo, §4.2 ve Tablo 2]({FOUNDATION}) · [Fast-FoundationStereo, Tablo 4]({FAST})", ""]
    middlebury = groups["middlebury2014"]
    if middlebury and all(r["noc_bad2_macro_pct"] != "" for r in middlebury):
        lines += ["### Middlebury H'de iki kamerada görülen alanlar", "",
                  "Yarı çözünürlüklü 15 çiftte, sol resmî maskede değeri 255 olan ve geçerli referans "
                  "disparitesi bulunan pikseller seçildi. Mutlak hata tam 2 piksel olduğunda piksel "
                  "doğru sayılır. Tahmini eksik piksel hata sayılır. Bu alanda yayın değerleri "
                  "FoundationStereo için %1,10 ve Fast-FoundationStereo için %2,20'dir. "
                  "Yerel değerleri iki ağırlıklandırmayla veriyoruz. Öğrenilmiş modellerin ayrıntılı "
                  "piksel reddi ve çift ağırlıklandırması yayın tablolarından doğrulanamıyor.", "",
                  "| Yerel yöntem | Örtülmeyen alanda BP-2 makro (%) | BP-2 havuzlanmış (%) | Makro kapsama (%) |",
                  "|---|---:|---:|---:|"]
        for row in middlebury:
            lines.append(f"| `{row['method']}` | {fmt(row['noc_bad2_macro_pct'])} | "
                         f"{fmt(row['noc_bad2_pooled_pct'])} | {fmt(row['noc_coverage_macro_pct'])} |")
        lines.append("")
    kitti = [ds for ds in groups if ds.startswith("kitti") and groups[ds]]
    if kitti:
        lines += ["Yerel D1 için maske tüm etiketli pikselleri içerir ve eksik tahminler hata sayılır. "
                  "Makro ortalamada her çift, havuzlanmış değerde her etiketli piksel eşit ağırlık alır. "
                  "Yayın tabloları çiftler arası ağırlıklandırmayı ve eksik tahmin politikasını tam belirtmediği için "
                  "rakamlar bu koşullarla yorumlanmalıdır.", "",
                  "| Veri kümesi | Yöntem | Yerel D1 makro (%) | Yerel D1 havuzlanmış (%) |", "|---|---|---:|---:|"]
        for ds in kitti:
            for row in groups[ds]:
                lines.append(f"| {PROTOCOL[ds][0]} | `{row['method']}` | {fmt(row['d1_macro_pct'])} | {fmt(row['d1_pooled_pct'])} |")
        lines.append("")
    lines += ["## Deneyin sınırları", "",
              "Bu çalışma açık referans etiketi bulunan değerlendirme çiftlerini kullanır. Gizli test sunucularına "
              "başvuru yapılmadı. Önceki proje deneylerinde ETH3D sahneleri ve üç KITTI 2015 çifti kullanıldı. "
              "Ayrıca Middlebury 2014 H içindeki Adirondack, Playtable ve Recycle sahnelerinin başka "
              "sürümleri önceki deneylerde yer aldı. Aynı fiziksel sahnenin farklı çekimleri veya "
              "çözünürlükleri bağımsız bir genelleme testi sayılmaz. "
              "KITTI 2015 özetindeki `previously_unused` satırları önceki üç çifti çıkarır. "
              "Yukarıdaki ana karşılaştırmalarda yayının tam bölümü esas alınır.", "",
              "SGBM ve diğer yerel yöntemlerde ağırlık eğitimi yapılmadı. Bir yöntemin daha düşük ortalama "
              "vermesi, her sahnede daha iyi sonuç vereceği anlamına gelmez. Bu yüzden eşleşmiş sahne sayıları da "
              "raporlandı. Seçilen yöntemi yeni kamerada doğrulamak için ayar seçiminde kullanılmayan sahneler gerekir.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=ROOT / "results" / "paper")
    parser.add_argument("--report", type=Path, default=ROOT / "docs" / "makale_karsilastirmasi.md")
    args = parser.parse_args()
    groups = {ds: compare(ds, args.results) for ds in PROTOCOL}
    rows = [row for group in groups.values() for row in group]
    if not rows:
        parser.error("Önce paper_benchmark.py ile bir veri kümesini tamamlayın.")
    # Okuma sırasında yarım dosya görünmemesi için çıktıyı aynı dizinde hazırlayıp değiştir.
    out = args.results / "comparison.csv"
    temp = out.with_suffix(f".{os.getpid()}.tmp")
    with temp.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(out)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temp = args.report.with_suffix(f".{os.getpid()}.tmp")
    temp.write_text(report(groups), encoding="utf-8")
    temp.replace(args.report)


if __name__ == "__main__":
    main()
