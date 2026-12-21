# Stereo eşleştirme ve güvenilir bölgelerden görüntü onarımı

Bu proje, bir stereo çiftinin bir bölümüne kontrollü bozulma ekler. Aynı sol SGBM eşleştiricisinin bozuk görüntüdeki sonucu (tur 0) ve karşı kameradan bilgi aktardıktan sonraki sonucu (tur 1 ve 2) karşılaştırılır. Kod, bilinen bozulma konumunu kullanır. Gerçek bir kamerada bozuk bölgeyi otomatik algılama ayrı bir araştırma adımıdır.

## VS Code ve ilk deney

Bu README’nin klasöründe PowerShell açın. Bu bilgisayarda eski projedeki ortam ve hazırlanmış perfect sahneler kullanılabilir. Başka bir bilgisayar için kurulum ve veri düzeni [üst rehberde](../README.md) verilmiştir.

```powershell
$workspace = (Resolve-Path '../../../..').Path
$py = Join-Path $workspace 'stereo_middlebury/.venv/Scripts/python.exe'
$data = Join-Path $workspace 'stereo_lab/datasets/data'
& $py experiment.py --demo --out calisma/demo
```

Sentetik kontrol yerel çalışır. İki düzlemin gerçek dispariteleri 8 ve 16 pikseldir. Kalibrasyon simülasyon içindir. Ölçülmüş metrik CSV’leri example_results altında yer alır. Tüm sonuçları yeniden üretmek için iki görünüşü de bozarak komutu tekrarlayın.

```powershell
& $py experiment.py --demo --views both --out calisma/demo --ply
```

## Middlebury 2014 üzerinde çalıştırma

İlk komut hazır üç perfect sahneyi 1/4 ölçekte işler. Başka bir bilgisayarda boş bir veri klasörünü seçip --download eklerseniz betik eksik görüntüleri indirir. Hızlı bir deneme için önce yalnız Adirondack seçilebilir. --ply, her koşul için üç nokta bulutu yazar ve disk kullanımını artırır.

```powershell
& $py experiment.py --data $data --out calisma/gercek --scenes Adirondack Recycle Playtable --scale 0.25 --ply
& $py experiment.py --data $data --out calisma/gercek --scenes Adirondack Recycle Playtable --scale 0.25 --views both --ply
```

Elle indirme için her sahneyi aşağıdaki gibi düzenleyin. Orijinal 2014 perfect dağıtımında disparity dosyasının adı disp0.pfm'dir. MiddEval3 paketinin dosya düzeni farklıdır.

```text
data/Adirondack/im0.png
data/Adirondack/im1.png
data/Adirondack/disp0.pfm
data/Adirondack/calib.txt
```

[Middlebury 2014 veri ve kalibrasyon açıklaması](https://vision.middlebury.edu/stereo/data/scenes2014/)

## Deneyleri okuma

- experiment.py bozulmaları, iterasyonları, ölçüm ve çıktıları yönetir. matching.py SGBM, sağ-sol tutarlılığı ve onarımı içerir. data_io.py veri indirme, PFM ve 3B dönüşümlerini içerir.
- Her çalışma temiz kontrol, Gaussian gürültü (σ = 15 ve 35 gri seviye) ve Gaussian bulanıklık (σ = 1,2 ve 2,5 piksel) üretir. Bozulma renk kanallarına uygulanır. Eşleştirme gri görüntüdedir.
- Her tur için CSV, float32 NPY disparite haritası ve aktarılan piksellerin maskesi üretilir (tur 0'da aktarım yoktur). PNG'lerde siyah geçersiz tahmin, diğer renkler sahneye özgü ortak disparite ölçeğidir. PLY dosyaları CloudCompare veya MeshLab ile aynı kamera açısından incelenebilir. Eksenler sağa, aşağı ve ileri yöndedir, birim mm'dir.
- CSV'de all bütün geçerli GT alanını, damaged_left sol bozulma alanını, common_first_last başlangıç ve son tahmini geçerli ortak alanı belirtir. Temiz kontrolde sol bozulma alanı boştur. Boş örneklemin metrikleri NaN'dır. transferred iki kamera için toplam kabul edilen piksel sayısıdır.
- bad2_all_pct tüm sonlu, negatif olmayan GT piksellerinde hesaplanır. Tahmin yoksa veya mutlak hata 2 çalışma pikselini aşıyorsa piksel hatalı sayılır. coverage_pct geçerli tahmin yüzdesidir. depth_mae_mm iki pozitif derinliği olan piksellerdeki mutlak derinlik hatası ortalamasıdır. Ölçümler resmi Middlebury sıralamasıyla doğrudan karşılaştırılamaz.
- seconds ilk sol eşleştirme ile o tura kadarki algoritma sürelerinin toplamıdır. Veri indirme, ölçüm, dosya yazma ve eşleştirici kurulumu dışarıdadır. Makine ve iş yükü süreyi etkiler.
- Kaydedilen sonuçlar ölçek, iterasyon sayısı, sahne, kamera seçimi ve tohuma göre ayrılır. Aynı ayarlar önceki çıktıları yeniler. Gürültü değişkenliğini incelemek için --seed 7 ve --seed 91 ile tekrarlayın. Aksi belirtilmedikçe tohum 42'dir.

Doğrulamada kullanılan sürümler Python 3.13.5, OpenCV 5.0.0 ve NumPy 2.5.1'dir.
