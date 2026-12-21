# Stereo görüntülerde bozulma, onarım ve disparite

Bir kamerada ayrıntı kaybolduğunda, diğer kameradan bilgi aktarmak eşleşmeyi ne zaman düzeltir? Bu proje, sabit bir OpenCV SGBM eşleyicisi kullanarak filtrelerin, pozlama düzeltmesinin ve karşı kameradan ayrıntı aktarımının etkisini ölçer. Disparite, aynı noktanın sol ve sağ görüntülerdeki yatay konum farkıdır. Bilinen dispariteden sapmayı piksel cinsinden ölçüyoruz.

| Ne arıyorsun? | Nerede? |
|---|---|
| Fatih’in yöntemleri, kodları, ders bağlantıları ve kendi sonuçları | [Fatih’in deney rehberi](fatih_deneyleri/README.md) · [Sonuçlar](fatih_deneyleri/results/) |
| Önceki Middlebury prototipi ve stereo laboratuvarı | [Önceki projeler](fatih_deneyleri/onceki_projeler/README.md) |
| Recep’in MGSR koduyla aynı girdilerde karşılaştırma | [Karşılaştırma rehberi](karsilastirma/README.md) · [Beş yöntemin hata yüzdeleri](karsilastirma/results/ortak_test/recep_ilk5_hata.csv) |
| Teslim raporu | [GitHub’da oku](karsilastirma/raporlar/FINAL_RAPOR.md) · [Word belgesi](karsilastirma/raporlar/FINAL_RAPOR.docx) |

## Fatih’in deneyleri

15 deney kolu, Middlebury 2014 H (15 çift), Middlebury 2021 (24), ETH3D (27), KITTI 2012 (194) ve KITTI 2015 (200) üzerinde sınandı. 460 kaynak çiftin her biri temiz, bulanık, düşük kontrastlı, gürültülü, pozlaması değişmiş ve karma bozulmalı koşullarda değerlendirildi. Yerel bozulmada yalnızca sol görüntünün bilinen bir bölgesi değiştirildi. Bu bölgenin maskesi puanlamada kullanıldı. Onarım yöntemi, hangi piksellerin değiştirildiğini bilmiyordu.

| Deney sorusu | Yapılan karşılaştırma | Ölçülen sonuç |
|---|---|---|
| Kontrast düştüğünde sabit bir işlem yeterli mi? | Ham SGBM ile CLAHE, yerel normalizasyon, bilateral filtre ve keskinleştirme | Düşük kontrastlı bölgede yerel normalizasyon, ham SGBM’ye göre hatayı **16,79 yüzde puan** azalttı. |
| Bulanık bölgede ayrıntıyı nereden almak daha iyi? | Aynı maskede hedef görüntünün kendi ayrıntısı ile hizalanmış karşı kamera ayrıntısı | Hata kendi ayrıntısıyla **0,90**, karşı kamera ayrıntısıyla **4,99 puan** azaldı. |
| Eşleşmeyi yeniden hesaplamak ne kazandırıyor? | Her turun ardından dispariteyi güncelleyip özgün karşı kameradan yeniden ayrıntı aktarma | Bulanık bölgede 1, 2 ve 3 turda hata sırasıyla **6,05 / 8,01 / 8,87 puan** azaldı. Düşük kontrastta üç tur hatayı **4,86 puan artırdı**. |
| Kameraların parlaklık farkı düzeltilebilir mi? | Güvenilir eşleşmelerden kazanç ve ofset kestirip ayrı görüntü bölgelerinde sınama | Genel pozlama koşulunda yalnız pozlama düzeltmesi tüm görüntüde hatayı **3,71 puan** azalttı. |
| Bulanıklığın yeri görüntü çiftinden kestirilebilir mi? | Hizalanmış yamalarda üç Gaussian ölçeği, ardından yalnız destek bulunan bölgede aktarım | Yerel yapay bulanıklıkta seçilen piksellerin **%91,27’si** bozuk bölgedeydi. Yöntem o bölgenin **%51,28’ini** buldu. |

Yukarıdaki hata farkları her kümede sahnelere, ardından beş kümeye eşit ağırlık verir. Hata yüzdesi, geçerli tahmin kapsamı ve geçerli tahminlerde ortalama mutlak hata ayrı ayrı sıralandığında, varsayılan beş kol **pozlama + bulanıklık**, **pozlama**, **bir**, **iki** ve **üç turlu aktarım** oldu. Son üçü aynı yaklaşımın tur sayısı deneyidir. Ayrıntılı hesaplar ve çift düzeyindeki ölçümler saklanır. [15 adayın sıralaması](fatih_deneyleri/results/yontem_siralamasi.csv) · [Geniş tarama](fatih_deneyleri/results/full/summary.csv)

## İlk çalıştırma

### Ham görüntüleri VS Code’da aç

Bu bilgisayarda [stereo-yerel.code-workspace](stereo-yerel.code-workspace) dosyasını **File → Open Workspace from File…** ile aç. Explorer’da **Ham stereo görüntüleri** altında `paper/middlebury2021/artroom1/im0.png` (sol) ve `im1.png` (sağ) doğrudan açılır. ETH3D görüntüleri `eth3d/<sahne>/` altında. Middlebury 2014 H ve KITTI çiftleri `paper/` altındaki ZIP arşivlerinden okunur. Ham veri dizini projenin yanındaki `../stereo_lab/datasets/` konumundadır.

Terminali bu README’nin bulunduğu depo kökünde aç. Aşağıdaki komutlar Windows PowerShell ve Python 3.13 içindir. macOS/Linux’ta ortamın Python yolu `.venv/bin/python` olur. Kaydedilmiş tabloları ve raporu görüntülemek için Python kurulumu gerekmez.

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py -m fatih_deneyleri.yontem_secimi --out runs/siralama.csv
```

Son komut depodaki 15 adayın ölçümlerinden ilk beşi yeniden hesaplar. Görüntüyle deneme için veri kökünü ayarla veya depo kökünde `datasets/` kullan. Veri dizilimi ve indirme kaynakları kişisel deney rehberindedir. Bu bilgisayardaki mevcut `stereo_lab/datasets` dizini de otomatik bulunur.

```powershell
# Başka bilgisayarda, aşağıdaki yolu kendi veri dizininle değiştir.
$env:STEREO_DATA_DIR = "D:\stereo_data"
& $py -m fatih_deneyleri.demo --dataset middlebury2014 --scene Adirondack --condition blur --out runs/demo.html --open
& $py -m fatih_deneyleri.run_benchmark --datasets middlebury2014 --limit 1 --conditions clean blur --out runs/ilk_deneme
```

VS Code’da bu depo kökünü açıp **Python: Select Interpreter** ile NumPy ve OpenCV’nin kurulu olduğu ortamı seç. **F5** demoyu hata ayıklayıcıyla açar. **Ctrl+Shift+B** aynı demoyu görev olarak çalıştırır. [Kayıtlı görsel örnek](fatih_deneyleri/results/ilk_bes/gorsel_ornek.html) dosyasını tarayıcıda da açabilirsin.

## Recep ile ortak deney

Aynı görüntüler, gerçek disparite haritaları ve değerlendirme maskeleri üzerinde iki farklı görüntü onarımının çıktıları ortak gri SGBM’ye verildi. Recep’in arşiviyle başlangıç ölçümleri eşleşen **621 çift/koşul** var. ETH3D’deki 594 deneme, 27 sahnenin 22 koşulundan oluşuyor. Bu grupta Fatih’in en düşük Bad-2 hatası üç turlu aktarımda **%46,23**, Recep’in MGSR yönteminde **%28,72**. Temiz 27 çiftte ise pozlama + bulanıklık **%23,58**, MGSR **%25,03** verdi. Bad-2, hatası iki pikseli aşan veya tahmin üretilemeyen referanslı piksellerin yüzdesidir. [Koşullara göre sonuçlar](karsilastirma/results/ortak_test/recep_ilk5_hata.csv)

Kişisel deneyler kendi başlarına çalışır. Karşılaştırma paketi bu yöntemleri içe aktarır. MGSR ile yeniden ölçüm için sabitlenmiş kaynak sürümü, RAFT-Stereo çıkarımı için ayrıca ağın kaynak kodu ve ağırlıkları gerekir. [Kurulum ve karşılaştırma komutları](karsilastirma/README.md)
