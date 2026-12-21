# Kontrast ve bulanıklık düzeltmesini RAFT-Stereo ile öğrenmek

Soruyu aynı görüntü çiftinde ölçüyoruz. Bir kamerada yerel kontrast kaybolduğunda veya görüntü bulanıklaştığında, öğrenilen bir ön işlem ham RAFT-Stereo'nun disparite hatasını azaltıyor mu? Temiz karedeki değişimi ayrıca ölçüyoruz.

## Model ne öğreniyor?

Her kamera için dört görüntü hazırlanır: özgün RGB, parlaklık kanalında CLAHE, Gauss filtresiyle yumuşatma ve keskinleştirme. Küçük ağ her piksel için üç düzeltme katsayısı üretir. Düzeltmeler ile özgün görüntünün farklarını ağırlıklandırıp özgün görüntüye ekler. Sağ ve sol kamera aynı küçük ağı kullanır. Ağın 1.347 eğitilebilir parametresi vardır. Başlangıçta bütün düzeltme katsayıları sıfırdır, dolayısıyla ilk sonuç ham RAFT ile aynıdır.

Scene Flow ağırlıklı RAFT-Stereo düzeltmeden geçen görüntülerden dispariteyi hesaplar. Etiketli piksellerdeki Smooth L1 kaybı RAFT üzerinden küçük ağa geri yayılır. Yalnızca küçük ağın ağırlıkları güncellenir. Pikseldeki gerçek bozulmanın konumu modelin girdileri arasında yer almaz. Bu deney Stereo Anywhere'ın tek görüntüden derinlik çıkaran kolunu içermez. [Resmî RAFT-Stereo kodu ve ağırlıkları](https://github.com/princeton-vl/RAFT-Stereo)

## Windows'ta çalıştırma

Komutları `stereo_lab` klasöründe çalıştır. Projedeki `vendor/RAFT-Stereo` dizini resmî kaynak kodunu, `models/raftstereo-sceneflow.pth` ise yazarların başlangıç ağırlıklarını içerir. Başka bir bilgisayara taşırken kaynak kodunu `6e93ed2169bd858dbb43033988563f3b0bb49506` sürümünden al. Ağırlığı resmî depodaki `download_models.sh` içinde verilen arşivden çıkar. Veri için `datasets/paper/data_stereo_flow.zip` (KITTI 2012) ve `datasets/paper/data_scene_flow.zip` (KITTI 2015) kullanılır.

```powershell
python -m venv .venv-raft
$py = '.\.venv-raft\Scripts\python.exe'
& $py -m pip install numpy scipy opencv-python opt_einsum
```

Bu ortama PyTorch kurarken Windows, Pip ve uygun CUDA sürümünü seç. Resmî sayfanın verdiği komuttaki `pip` yerine `& $py -m pip` yaz. RTX 3050 Laptop 4 GB için önce aşağıdaki küçük koşuyu kullan. [PyTorch kurulumu](https://pytorch.org/get-started/locally/)

```powershell
& $py -c "import torch; print(torch.__version__, torch.cuda.is_available())"
& $py raft_ders_deneyi.py --checkpoint models/raftstereo-sceneflow.pth --pilot 2 --steps 2 --val-every 2 --out results/raft_pilot_gpu
& $py raft_ders_deneyi.py --checkpoint models/raftstereo-sceneflow.pth --out results/raft_kitti
```

CPU kontrolü için `--device cpu` eklenir. Her deney yeni bir çıktı klasörü ister. GPU belleği yetersizse önce `--crop 96 192 --iters 2` ile dene. Tam kare değerlendirmesi sırasında bellek yetersizse `--scale 0.375` de kullan. Ölçeği veya yineleme sayısını değiştirince karşılaştırma yöntemleri aynı ayarla yeniden ölçülür.

## Deney ve sonuçlar

- KITTI 2012'de tohum 42 ile 160 çift eğitime, 34 çift doğrulamaya ayrılır. Eğitimde rastgele bir sahne ve koşul seçilir. Sağ ve sol görüntü aynı koordinatlardan kırpılır. KITTI 2015'in 200 çifti test için ayrılır. Bölümleme çift kimliğine dayanır. Sürüş sekansı düzeyinde bağımsızlık ayrıca doğrulanmamıştır.
- Temiz, yalnız solda düşük kontrast ve yalnız solda bulanıklık koşulları kullanılır. Varsayılan ölçek 0,5 ve güncelleme sayısı 4'tür. 300 eğitim adımı içinde her 100 adımda doğrulama yapılır. Üç koşulda tam kare Bad-3 ortalaması en düşük olan ağırlık seçilir. Başlangıç da aday olduğu için en iyi adım sıfır olabilir.
- Testte yedi yöntem aynı çiftleri ve maskeleri görür: ham RAFT, öğrenilen ön işlemle RAFT, sabit CLAHE/Gauss/keskinleştirme ile üç ayrı RAFT, ham SGBM ve uyarlamalı SGBM. Önceki tam çözünürlüklü SGBM sonuçları ayrı deney koşuludur.
- `test_summary.csv` içinde `case=blur`, `region=roi` satırlarında `bad_gt_macro_pct` sütununu karşılaştır. Bu, bozuk dikdörtgendeki mutlak hatası **3 özgün pikseli aşan veya tahmini eksik** etiketli piksellerin sahne ortalamasıdır. `coverage_macro_pct` tahmin üretilen oranı verir. Aynı yöntemlerin `case=clean`, `region=all` satırları temiz karedeki maliyeti gösterir. Ölçülebilir etiketi olmayan bölgeler atlanır ve çift sayısı özet satırında yer alır.
- `test_pairs.csv` çift düzeyinde sayaçları, `validation.csv` seçim puanlarını, `run.json` ayar ve sahne kimliklerini, `adapter_best.pt` küçük ağın seçilen ağırlıklarını saklar. KITTI 2015 önceki proje araştırmalarında da incelendi. Yeni veri üzerinde genelleme iddiası için bağımsız bir çekim kümesi gerekir.

## SGBM çalışması literatürde nereye oturuyor?

Bu hedefli taramada SGBM'yi kendi işlem hattında kullanan en az üç ayrı makale doğrulandı. İkisi SGBM algoritmasında değişiklik bildiriyor. Birinde OpenCV SGBM filtre deneyinin temel eşleştiricisi. Bu sayı tüm literatür için bibliyometrik bir toplam değildir.

| Çalışma | SGBM'nin rolü | Bizim deneyle ilişkisi |
|---|---|---|
| Zhang ve ark., Measurement, 2023 | Su altında görüntü iyileştirme, değiştirilmiş eşleştirme penceresi ve semantik bilgiyle disparite aralığı | Ön işlemle eşleştirme algoritmasındaki değişikliğin katkıları ayrı sınanabilir. [Makale](https://doi.org/10.1016/j.measurement.2023.113147) |
| Chen ve ark., Measurement, 2025 | Su altı engelleri için uyarlamalı kontrast iyileştirmesi ve değiştirilmiş çok iş parçacıklı SGBM | Kontrast ve SGBM'yi birlikte kullanmanın yayımlanmış örneği. [Makale](https://doi.org/10.1016/j.measurement.2025.117329) |
| Sánchez Trejo ve ark., 2026 | KITTI 2015 üzerinde OpenCV SGBM ile medyan, Gauss ve bilateral filtreleri karşılaştırma | Ders filtreleriyle SGBM deneyimize en yakın örnek. Metrik ve kapsama tanımları sayısal kıyasta önemlidir. [Makale](https://www.terc.mx/index.php/terc/article/view/505) |

Bu projede incelenebilecek katkı, tek taraflı bozulmada işlem seçiminin aynı sahnenin sağlam ve bozuk bölgelerini nasıl etkilediğidir. Düşük kontrastta kalan zayıf dokuyu belirginleştirmek veya gürültüyü kenarları koruyarak azaltmak bazı eşleşmeleri düzeltir. Tamamen örtülmüş, doygun veya ağır bulanıklıkla ayrıntısı kaybolmuş bir bölgede filtreleme eksik stereo gözlemini geri getiremez. Makale düzeyinde bir katkı iddiası için sabit filtrelerle karşılaştırmaya ek olarak gerçek kamera bozulmaları ve sahne bazında eşleşmiş hata farklarının belirsizliği de incelenmelidir.
