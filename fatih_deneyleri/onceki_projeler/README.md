# Fatih'in iki önceki stereo projesi

Bu iki proje finaldeki beş yöntemin geliştirme geçmişini gösterir. Python betikleri önceki projelerden aynen alınmıştır. Başlangıçtaki Middlebury deneyi onarım için bilinen bozulma maskesini kullanır. Daha sonraki ders deneyinde maske görüntülerden tahmin edilir; gerçek bozulma konumu değerlendirme için saklanır. Metriği, çözünürlüğü ve maskeyi eşleştirmeden iki tablodaki yüzdeleri karşılaştırmayın.

| Proje | Kaydedilmiş deney | Sonuçların yeri |
|---|---|---|
| [stereo_middlebury](stereo_middlebury/README.md) | İki düzlemli sentetik kontrolde, sol taraf veya iki taraf bozukken SGBM başlangıcı ve iki onarım turu. Her görünüm seçeneği için 45 metrik satırı. | `stereo_middlebury/example_results/native_iter2/synthetic/metrics_*_seed42.csv` |
| [stereo_lab](stereo_lab/README.md) | Middlebury 2014, ETH3D ve KITTI 2015'ten 33 çiftte kontrollü bozulma taraması (4.752 satır), ayrı ders deneyi (1.320 satır), 13 ortamda yöntem seçimi ve 60 pencere ayarı kaydı. | `stereo_lab/results/{benchmark,ders_deneyi,held_out,tuning}.csv` |
| [Temiz çiftlerde yöntem karşılaştırması](stereo_lab/docs/makale_karsilastirmasi.md) | Beş veri kümesinde 460 çift × 12 yöntem = 5.520 çift-yöntem ölçümü. Karşılaştırma dosyasındaki yayın sütunları literatürden alınmıştır. | `stereo_lab/results/paper/*_pairs.csv`, `*_summary.csv`, `comparison.csv` |
| [RAFT ön işlem pilotu](stereo_lab/docs/raft_ders_deneyi.md) | Test kodu ve küçük öğrenilebilir ön işlem ağının işlev kontrolü. Kayıtlı koşuda CPU'da **1 eğitim adımı, 1 eğitim, 1 doğrulama, 1 test çifti** kullanıldı. Test çiftindeki farklı yöntem/koşul/bölge satırları örnek sayısını artırmaz. | `stereo_lab/results/raft_islev_kontrolu/{run.json,validation.csv,test_pairs.csv,test_summary.csv}` |

`raft_ders_deneyi.py` ayrıca 160 eğitim, 34 doğrulama ve 200 test çifti ile koşulabilecek bir deney tanımlar. Bu arşivdeki pilot, o tam eğitimin başarı sonucu değildir. Finaldeki hazır RAFT-Stereo çıkarımı ayrı bir deneydir. `run.json` içindeki iki makineye özel mutlak yol bu kopyada proje-göreli olarak yazılmıştır. Tohum, çift kimlikleri ve ölçümler korunmuştur.

## Bu bilgisayarda iki giriş noktasını kullan

PowerShell'i **bu README'nin bulunduğu** `onceki_projeler` klasöründe açın. Komutlar mevcut Python ortamını ve veri dizinlerini kullanır. Çıktılar `calisma` altında oluşur.

```powershell
$workspace = (Resolve-Path '../../..').Path
$py = Join-Path $workspace 'stereo_middlebury/.venv/Scripts/python.exe'
$labData = Join-Path $workspace 'stereo_lab/datasets'
$mbData = Join-Path $labData 'data'

# Önceki ilk deney: gerçek Adirondack çiftinde iki onarım turu.
& $py stereo_middlebury/experiment.py --scenes Adirondack --data $mbData --scale 0.25 --iterations 2 --out calisma/middlebury
# Önceki ikinci deney: her veri kümesinden bir temiz gerçek çift.
& $py stereo_lab/benchmark.py --data $labData --scenes-per-dataset 1 --methods sgbm --cases clean --out calisma/lab_smoke.csv
```

Her iki komut yeni klasörde doğrulandı. Middlebury kontrolü 45 satır verdi. Laboratuvar kontrolü Adirondack, delivery_area_1l ve KITTI 000000 çiftlerinde tam görüntü / sol bölge olmak üzere altı satır verdi. Bu son kontrolün çıktıları yukarıdaki arşiv ölçümlerine eklenmedi.

## Depoyu farklı bir bilgisayarda açarsanız

Klasik yöntemler için uyumlu bir Python ortamında `python -m pip install -r stereo_lab/requirements.txt` çalıştırın. Terminali bu klasörde tutup örneklerdeki `& $py` yerine `python` kullanın. Veri olmadan `python stereo_middlebury/experiment.py --demo --out calisma/demo` ile başlayabilirsiniz. Gerçek perfect sahneler için `experiment.py --download --data <dizin>` gerekli dosyaları indirir. Beş kümelik taramanın veri düzeni [veri rehberinde](stereo_lab/docs/DATA_SOURCES.md), doğrulama kayıtları [dosya özetlerinde](stereo_lab/docs/veri_SHA256SUMS.txt) yer alır. Yeni ölçüm için kendi dizininizi her betiğe `--data` ile verin.

RAFT pilotu için ayrıca PyTorch ve modelin bağımlılıkları gerekir. [RAFT kılavuzundaki](stereo_lab/docs/raft_ders_deneyi.md) sürüm, indirilecek kaynak kodu ve ağırlığı tanımlar. Hazır kaynak ve ağırlıklarınız varsa `raft_ders_deneyi.py` komutuna `--repo <RAFT-Stereo klasörü> --checkpoint <raftstereo-sceneflow.pth> --data <stereo_lab veri kökü> --out <yeni klasör>` geçin. Önceki dokümanlardaki `datasets/`, `models/`, `vendor/` yolları eski çalışma dizinine göredir.

Bu arşivde kişisel Python kodu, bağımlılık listeleri, raporlar, veri kaynağı manifestoları ve sonuç CSV'leri bulunur. Ham görüntü/veri paketleri, üçüncü taraf kaynak depoları, sanal ortamlar, checkpoint'ler, ara işçi önbellekleri, çok sayıdaki PLY/NPY ve üretilmiş PNG dosyaları eski çalışma dizinlerinde kalır.
