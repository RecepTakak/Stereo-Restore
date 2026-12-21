# Recep’in deney koşullarında final yöntemlerinin ölçümü

`recep_ilk5_hata.csv` beş yöntemi ve MGSR’yi yan yana verir. Sayılar Bad-2 yüzdesidir. İlk olarak her çiftte gerçek disparitenin sonlu olduğu bütün pikseller alınır. Mutlak hata iki pikselden büyükse veya tahmin boşsa o piksel hatalıdır. Satırdaki oran çiftlere eşit ağırlık verir. Aynı sahneden gelen farklı bozulma ve kamera tarafları fiziksel sahne sayısını artırmaz.

- `mgsr_shared_gray` sütununda MGSR’nin döndürdüğü görüntülere Fatih’in yöntemleriyle aynı gri, 5×5 üç yönlü SGBM uygulanır. Aynı grubun tüm çiftlerinde mevcutsa yazılır.
- `mgsr_original_color` sütunu Recep’in özgün renkli SGBM zincirini gösterir. `*_source` alanı ölçümün bu bilgisayarda hesaplandığını (`yerel`) veya aynı başlangıç imzası doğrulandıktan sonra özgün arşivden alındığını (`arsiv`) belirtir.
- `recep_archived_match` küme, sahne, koşul ve renkli ham SGBM’nin beş sayısal ölçüsü eşleşen gruptur. Başlangıç imzası Bad-1, Bad-2, kapsama, geçerli tahminlerde ortalama mutlak hata ve referans piksel sayısını kapsar. Her ölçünün mutlak farkı 0,00001’den küçüktür. Özgün yazar piksel dizilerinin içerik özetini paylaşmadığında bu kontrol iki ayrı makinedeki girdileri bayt düzeyinde belgelemez. Bu bilgisayarda hesaplanan kollar aynı görüntü, etiket ve maskeyi kullanır. Bunların özetleri `recep_final_pairs.csv` içinde bulunur.
- `local_control` özgün yayımlanmış arşiv satırıyla eşleştirilmemiş ek deneyleri gösterir. Aynı sınırlı sahnelerde eklenen bulanıklık ve pozlama gerçek görüntüye sayısal olarak uygulanır. `trainingH_px` satırları Middlebury yarım çözünürlük etiketinin birimini kullanır.

## ETH3D’nin hangi protokolü kullanıldı?

Recep’in `results/development/eth3d.csv` dosyası 27 etiketli sahnede 594 deney içerir. Girdiler iki kamera için de gerçek ETH3D görüntüleridir; hasar dondurulmuş `provenance/frozen.zip/weather_cases.py` içindeki `damage` ve `mixtures` fonksiyonlarıyla üretilir. Sabit tohum 19631’dir. Bozulan kamera kimliği, sahnenin sıralanmış listedeki konumuna göre değişir. Arama genişliği 128’dir. Puanlamada özgün ETH3D çözünürlüğünde **Bad-2** kullanıldığı için başka bir deneyde raporlanan 384 genişlikte Bad-1 ile sonuçlar aynı satıra konulmaz.

Başlangıçta final projesinin ortamında 22 koşul/sahne yürütülür. Su damlası (`droplets`) içeren tekli ve karma koşullarda kullanılan kayan noktalı kırılma, yumuşatma ve yeniden örnekleme adımları sürümlere duyarlıdır. Başlangıç imzası eşleşmediğinde, özgün arşivin NumPy 2.2.6 ve OpenCV 4.13.0.92 sürümleriyle yeniden üretilmiş koşul kullanılır. O koşuldaki Fatih’in **bütün yöntemleri** aynı ortamda yeniden çalışır. Satırın gerçek sürümleri çift CSV’sinde yer alır. Bu karşılaştırma NumPy ve OpenCV değişikliklerinin etkilerini tek tek ayırmaz.

## Yeniden üretim

`final` klasöründe proje Python’u ile (örnek Windows yolları):

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m karsilastirma.recep_final_hata --suite local
& $py -m karsilastirma.recep_final_hata --suite eth3d --workers 6 --eth-mgsr-gray clean
python -m venv .venv-recep
& .\.venv-recep\Scripts\python.exe -m pip install numpy==2.2.6 opencv-python-headless==4.13.0.92
& .\.venv-recep\Scripts\python.exe -m karsilastirma.recep_final_hata --suite droplets --workers 4
& $py -m karsilastirma.recep_final_hata --suite merge
```

Ana ETH3D deneyinde `--eth-mgsr-gray all` verilirse aynı gri MGSR ilk geçişte de hesaplanır. Varsayılan ilk geçiş yalnızca 27 temiz çifti ve kapsamı ayrıca belirtilen yerel grupları içerir. Teslim edilen nihai sonuçlarda aşağıdaki ek geçiş de tamamlandı. **594/594 koşulda ortak gri MGSR ölçüldü** ve ETH3D'nin her koşul satırında gri MGSR sonucu bulunur.

İlk birleştirmeden sonra 15 adayı tekrarlamadan, 594 ETH3D koşulundaki **ortak gri MGSR** aşağıdaki komutlarla ölçülebilir. Her ölçüm iki girişin, etiketin ve maskenin SHA-256 kimliklerini ilk çalıştırmayla karşılaştırır. Aynı restorasyon ayrıca özgün renkli SGBM ile işlenir ve arşivdeki beş MGSR metriği sayısal olarak kontrol edilir. `recep_final_gray_main.csv` ve `recep_final_gray_droplets.csv` yerel renkli Bad-2 değerini ve beş ölçünün birlikte eşleşip eşleşmediğini kaydeder.

```powershell
& $py -m karsilastirma.recep_final_hata --suite gray --eth-gray-group main --workers 7
& .\.venv-recep\Scripts\python.exe -m karsilastirma.recep_final_hata --suite gray --eth-gray-group droplets --workers 3
& $py -m karsilastirma.recep_final_hata --suite merge
```

Kullanıma hazır toplu dosyalar `recep_ilk5_hata.csv` (beş yöntem yan yana), `recep_final_methods.csv` (tüm yöntemlerin grup ortalamaları), `recep_final_pairs.csv` (çift düzeyindeki ölçümler) ve `recep_final_run.json` (koşum denetimleri) dosyalarıdır. Adında `_eth_`, `_eth_droplets_`, `_local_` veya `_gray_` geçen CSV’ler hesaplama aşamalarına aittir. Özellikle ilk ETH3D geçişinin 108 damlacık deneyi toplu sonuçlarda özgün sürümde elde edilen ölçümlerle değiştirilmiştir.

594 deneyde ortalama Bad-2 ortak gri MGSR ile %28,7187, yerel renkli MGSR ile %27,4333 ve özgün renkli arşivde %27,4321 çıktı. Ham renkli SGBM’nin beş metriği 594 koşulun tamamında eşleşti. MGSR restorasyonundan sonra renkli zincirde aynı beş ölçü 227 koşulda bütünüyle eşleşti. Tek bir çiftte en büyük yerel/arşiv Bad-2 farkı 0,19458 yüzde puandı. Renkli denetimin koşul bazındaki sonuçları `recep_final_renk_kontrol.csv` dosyasındadır.
