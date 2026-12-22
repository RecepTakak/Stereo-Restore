# Recep karşılaştırmasının kaynağı ve protokolü

`Stereo-Restore-main.zip`, proje sahibinin sohbete yüklediği arşivin aynısıdır.
SHA-256 değeri `538397ffbe3b98045d22220f9dcbfe6b924c50a34c3bcbd205848c8069208d6f`.
`run_recep.py` arşivdeki MGSR (field15b), SGBM, puanlama ve veri okuyucularını kullanır.

## Aynı çiftte karşılaştırma

Depo kökünde, seçtiğiniz Python ortamından çalıştırın. Depodaki özgün arşivi doğrulamak için önce `python -m karsilastirma.referans_arsivi` komutunu kullanın. [Karşılaştırmadaki sabit Git sürümü](https://github.com/RecepTakak/Stereo-Restore/tree/b5e2dc27003729831fde913395b57aa85a61a56a)

```powershell
python -m karsilastirma.run_recep --suite local
python -m karsilastirma.run_recep --suite archive
python -m karsilastirma.run_recep --suite audit
```

Yerel koşu varsayılan olarak seçilmiş beş Fatih yöntemini karşılaştırır ve
`karsilastirma/results/ilk_bes/recep/` altına yazar. `audit` aynı klasördeki son yerel
koşuyu okur. Eski 15 Fatih adayını yeniden çalıştırmak için `local` ve
`audit` komutlarına `--profile all` ekleyin. Tarihsel geniş sonuçlar
`karsilastirma/results/recep_local_pairs.csv` dosyasında saklanır. `archive` kipi
özgün ZIP’in kayıtlı ölçülerini özetler; yeni yöntem tahmini üretmez.

* `recep_local_pairs.csv`: Her yöntem aynı sol/sağ BGR çiftini, kalibrasyonu, doğruluk maskesini ve ölçeği kullanır. `matcher=final_gray` ile filtreleyince aynı gri SGBM altında ham, MGSR ve final kolları karşılaştırılır. `matcher=recep_color` ise Recep'in özgün renkli SGBM eşleştiricisinde ham ve MGSR sonuçlarını verir. Bu iki eşleştiricinin parametreleri farklıdır.
* `recep_local_summary.csv`: Çiftler eşit ağırlıklıdır. Sıfıra yakın farkların genellenebilirliği için sahne sayısını da okuyun. Eksik tahmin tüm referanslı pikseller üzerinden hesaplanan Bad-2'de hatadır. `valid_mae_px` yalnız sonlu tahminlerdeki piksel hatasıdır.
* `mb21_default`: 24 standart Middlebury 2021 çiftinde, kaynakların çeyrek ızgarasında ölçüm. Bu dosyalar 344 çapraz pozlama veya 355 eşit ayar kombinasyonunun tamamını içermez.
* `mb14_perfect_default`: Projede bulunan Adirondack, Playtable ve Recycle'ın standart perfect çekimleri. `mb14_trainingH_EL`: resmi trainingH paketindeki MotorcycleE (pozlama), PianoL ve ArtL (aydınlatma), ayrıca Motorcycle ve Piano kontrolleri. Son grupta çeyrek H ızgarası ve 2 H pikseli eşiği kullanılır. 2014 perfect veya 2021 sütunlarıyla seviyeler doğrudan kıyaslanamaz. [Middlebury E/L tanımı](https://vision.middlebury.edu/stereo/eval3/MiddEval3-newFeatures.html)
* `mb21_controlled`: artroom1, chess1 ve skates1 standart çiftlerinin her birine çalışma ızgarasında ayrı sol yerel bulanıklık, ayrı sol yerel kontrast kaybı ve ayrı sol tam-kare pozlama dönüşümü uygulanır. Bu dokuz çift/koşul gerçek sahnelerden türetilmiştir. Yerel koşullarda `roi` ve `outside` maskeleri yalnız puanlamaya verilir.
* `recep_protokol_kontrol.csv`: Varsayılan çekimin renkli ham SGBM Bad-1, Bad-2, kapsama, MAE ve referans piksel sayısını arşivde aynı sahnenin sonuçlarıyla karşılaştırır. Eşleşme varsa ölçülerin benzerliğini gösterir; tek başına iki görüntünün bayt özdeşliğini doğrulamaz. OpenCV sürümü ve sistem, sayısal sonucu etkileyebilir.

Teslim edilen koşuda 24 standart 2021 ve üç perfect 2014 çiftinin tamamında beş ham ölçü arşivde birer tek satırla 0,00001 toleransında eşleşti. Renkli SGBM + MGSR ölçüleri de 27 çiftin 25'inde bu toleransta eşleşti. Diğer iki çiftte Bad-2 farkının mutlak değeri en çok 0,00671 yüzde puanıydı. Yerel ortam OpenCV 5.0.0 ve NumPy 2.5.1 kullandı; özgün arşiv OpenCV 4.13.0.92 ve NumPy 2.2.6 belirtiyor. Doğrudan kıyaslanan final ve MGSR kolları tek yerel ortamda yürütüldü.

## Recep'in sonuç dosyalarından hesaplanan karşılaştırmalar

`recep_arsiv.csv` özgün saklı Princeton ve Middlebury 2021 koşullarını içerir. `recep_arsiv_gelistirme.csv` Middlebury 2005/06 ve 2014, DrivingStereo, ETH3D, Spring, RobustSpring, StereoWaterdrop geliştirme sonuçlarını içerir. Bu tablolarda final yöntemlerinin yeni tahmini yoktur. `R1_proxy` temiz referans görüntülerinde alınmış tahminden bir pikselden büyük sapmadır; gerçek geometrik etiketli Bad-2'den ayrı yorumlanır.

## Ham veri geldiğinde tüm özgün koşulları çalıştırma

Arşivdeki `data/README.md` klasör düzenini tarif eder. Middlebury için `middlebury2021/<sahne>/` altında PFM ve kalibrasyon, `middlebury2021ambient/<sahne>/<ışık>/` altında iki kameranın tüm pozlama PNG'leri gerekir. Princeton için `princeton/extracted/` altında sağ/sol 8 bit görüntüler ve `intermetric_rgb_left/` altındaki referans derinlik haritaları gerekir. Uygun klasörleri içeren üst dizini `--data` ile verin. Yeni çıktılar her veri kipi için ayrı adla yazılır.

```powershell
python -m karsilastirma.run_recep --suite cross --data D:/stereo_data
python -m karsilastirma.run_recep --suite m2021 --data D:/stereo_data
python -m karsilastirma.run_recep --suite princeton --data D:/stereo_data
```

Princeton varsayılanı sahne 3 ve 4, her çekim için 0–9, gündüz/gece ve tüm hava koşullarıdır. Ölçüm özgün kırpmayı, yarım ızgarayı ve kaynak çözünürlükte 2 piksel eşiğini kullanır. Bir sahne/seçili hava için `--scenes scene3 --shots 0 --settings clear rain15` kullanılabilir. Deneme koşularında `--out` ile ayrı klasör seçilmelidir. Orijinal Princeton veri arşivi yaklaşık 26,1 GB'tır. [Princeton veri kaynağı](https://github.com/gruberto/PixelAccurateDepthBenchmark) · [Middlebury 2021 pozlama verileri](https://vision.middlebury.edu/stereo/data/scenes2021/)
