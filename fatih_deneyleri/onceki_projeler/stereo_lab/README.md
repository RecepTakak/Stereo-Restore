# Bozulmuş stereo görüntülerde SGBM ve güvenilir ayrıntı aktarımı

Amaç, bir kamerada kaybolan dokuyu karşı kameradan almanın hangi koşullarda eşleştirmeye yardımcı olduğunu ölçmektir. Başlangıç algoritması OpenCV StereoSGBM'dir. Bu sürüm bağımsız bir deney klasörüdür. Kaynak kamera, gerçek disparite ve bozuk bölge maskesi tahmin sırasında yöntemlere verilmez.

## VS Code ile çalıştırma

Bu proje ilk 33 çiftlik bozulma deneyini ve beş kümedeki temiz 460 çift karşılaştırmasını içerir. Veri, bağımlılık ortamı ve RAFT ağırlıkları dışarıdan sağlanır. Bu bilgisayarda aşağıdaki komutları bu README’nin bulunduğu klasörden çalıştırın. Başka bir makinede kendi Python ortamınızı ve veri yolunuzu belirtin. Kurulum ve arşiv kapsamı [üst rehberde](../README.md) açıklanır.

```powershell
$workspace = (Resolve-Path '../../../..').Path
$py = Join-Path $workspace 'stereo_middlebury/.venv/Scripts/python.exe'
$data = Join-Path $workspace 'stereo_lab/datasets'
& $py benchmark.py --data $data --scenes-per-dataset 1 --methods sgbm --cases clean --out calisma/smoke.csv
& $py benchmark.py --data $data --out calisma/benchmark.csv
```

## Kodda hangi dosyadan başlamalı?

| Dosya | Görev |
|---|---|
| data_io.py | Stereo çifti, kamera kalibrasyonu ve referans dispariteyi okur. Çözünürlük değişince piksel birimlerini dönüştürür. |
| matching.py | Önceki projedeki SGBM parametrelerini ve işaretleri korur. Yeni yöntemler aynı eşleştirici kurulumunu kullanır. |
| methods.py | Sekiz yöntemin ortak predict arayüzü. Ön işleme, Census tabanlı aday seçimi, tek ve iki turlu ayrıntı aktarımı burada. |
| benchmark.py | Aynı çifte, aynı yer ve tohumda bozulma uygular. Temiz görüntü, gürültü, bulanıklık, kontrast kaybı ve birleşik bozulmayı ölçer. |
| select_method.py | Bir fiziksel ortamı dışarıda tutar, diğer ortamlarda Bad-2 ortalamasına göre yöntem seçer. Seçilen yöntemi ayrılmış ortamda SGBM ile karşılaştırır. |
| tune_sgbm.py | Üç pencere boyutunu Middlebury'de dener. Seçilen ayar ve başlangıç ayarını KITTI'de ölçer. |
| compare_pair.py | Kendi doğrultulmuş stereo çiftinizden NPY disparite ve ortak renk ölçekli PNG üretir. |
| external_model.py | Eğitilmiş başka bir modele verilecek deney görüntülerini dışa aktarır. Geri dönen NPY tahminini aynı GT ve maskelerle puanlar. |
| docs/ | Literatür, checkpoint ve eğitim verileri, GPU'da kullanım, ince ayar planı ve verilerin kaynakları. |
| examples/ | KITTI 000000 bulanıklık örneğinin metrik CSV’si. Görüntüler ve NPY tahminler deneyle yeniden üretilebilir. |

## Bir makaledeki modeli bizim koşulumuzda değerlendirme

İlk komut hafızada oluşturulan deney çiftini kayıpsız PNG olarak diske yazar. Bu çifti modelin kendi çıkarım programına verin. Ayrıntılı kurulum ve checkpoint seçimi için `docs/model_gelistirme.md` dosyasına bakın. Renkli görselleştirme yerine sol referanslı kayan noktalı dispariteyi NPY olarak kaydedin. Model içeride resmi büyütüyorsa, çıkışı girdi boyutuna getirirken yatay disparite değerlerini de aynı oranda dönüştürün.

```powershell
& $py external_model.py --data $data --dataset KITTI2015 --scene 000000 --case blur --views left
& $py external_model.py --data $data --dataset KITTI2015 --scene 000000 --case blur --views left --prediction tahmin.npy --model FoundationStereo
```

## Kendi kamera çiftiniz

```powershell
& $py compare_pair.py sol.png sag.png --range-px 128 --methods sgbm adaptive_sgbm iterative_sgbm
```

İki görüntü aynı çözünürlükte olmalı, hareketli sahnede eşzamanlı çekilmeli ve epipolar doğrular aynı satırlara gelecek biçimde doğrultulmalıdır. --range-px çalışma çözünürlüğündeki yatay arama genişliğidir. PNG renkleri yalnızca sunum içindir. NPY dosyasında geçersiz pikseller NaN, geçerli dispariteler piksel birimindedir.

## Sonuçlar nasıl okunur?

Her CSV satırı bir veri kümesi, sahne, bozulma, kamera seçimi, yöntem ve değerlendirme alanına karşılık gelir. Bir görüntüde seçilen sol dikdörtgen `left_roi`, tüm etiketli pikseller `all` ile gösterilir. Bad-2 hem geçersiz tahminleri hem de iki çalışma pikselini aşan hataları sayar. MAE ve RMSE sonlu tahminlerde hesaplandığı için kapsamayı yanlarında okuyun. Süre I/O ve bozulma üretimini dışarıda bırakır, eşleştiricinin kurulması ve ön işleme dahildir. Yöntemlerin koşullara göre sıraları keşif amaçlıdır; testteki kazananın skorunu gelecekteki performans olarak kullanmayın.

## Makalelerdeki çiftlerle yapılan deney

[Karşılaştırma raporu](docs/makale_karsilastirmasi.md) her yöntem için ölçülen hata ve kapsama oranlarını, [betik rehberi](docs/skript_rehberi.md) ise çalıştırılacak dosyaları açıklar. Yayımlanmış sayılar, projenin kendi ölçümleri ve seçilen piksel maskesi raporda belirtilir.

Makale karşılaştırmasında özgün, temiz görüntüler kullanılır. Önceki bulanıklık ve kontrast deneylerini incelemek için [ders deneyine](docs/dersten_stereoya.md) bakabilirsiniz.

Aşağıdaki komutlar bu makinede `stereo_lab` klasöründen çalıştırılır. Yeni bir makinede Python ortamına `requirements.txt` içeriğini kurun ve `$py` değişkenine o ortamın Python yolunu verin.

```powershell
# Yukarıdaki $py ve $data değişkenlerini aynı terminalde kullanın.
& $py paper_data.py download --help
foreach ($dataset in 'eth3d','kitti2012','kitti2015','middlebury2014','middlebury2021') {
    & $py paper_benchmark.py --data $data --dataset $dataset --out calisma/paper --workers 2
    if ($LASTEXITCODE -ne 0) { throw "$dataset deneyi tamamlanamadı." }
}
& $py paper_compare.py --results calisma/paper --report calisma/makale_karsilastirmasi.md
```

Her veri kümesinin çift bazındaki sonuçları ve yöntem ortalamaları `results/paper/` içinde saklanır. Büyük görüntülerde RAM kullanımını azaltmak için `--workers 1` kullanabilirsiniz. Aynı deney kesintiden sonra tamamlanmış sahnelerden devam eder. Girdi görüntülerini değiştirirseniz yeni bir `--out` klasörü seçin.
