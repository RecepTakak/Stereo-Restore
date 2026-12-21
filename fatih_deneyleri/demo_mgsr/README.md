# MGSR sınıf demosu

Bu demo üç hazır ETH3D stereo çiftini Recep Takak’ın dondurulmuş `field15b` sürümünden geçirir. Her örnekte giriş ve onarım sonrasındaki kamera görüntülerini, aynı gri SGBM ile hesaplanan iki disparite haritasını ve referansa göre düzelmiş veya bozulmuş pikselleri gösterir. Görüntüler ve referans etiketleri bu klasördedir. Koşu sırasında internet bağlantısı gerekmez.

## Tek komutla çalıştırma

VS Code’da `final` klasörünü aç. PowerShell terminalinde aşağıdaki komutu çalıştır.

```powershell
.\.venv\Scripts\python.exe .\demo_mgsr\demo.py
```

Betik üç çifti yeniden işler. Tamamlandığında varsayılan tarayıcıda **MGSR_Demo.html** açılır. Tarayıcı otomatik açılmadığında dosyayı doğrudan açabilirsin. Projeyi taşıdığında `demo_mgsr`, `fatih_deneyleri` ve `karsilastirma` klasörleri `final` içinde yan yana durmalı.

Hazır gösterim için [MGSR_Demo.html](MGSR_Demo.html) dosyasını aç. Bu tek HTML, son koşunun bütün görsellerini içerir. Tarayıcı düğmeleri ve yakın plan görünümü çevrimdışı da çalışır.

Yeni bir bilgisayarda projenin Python ortamı henüz kurulmamışsa, `final` klasöründe bir kez `py -3.13 -m venv .venv` ve ardından `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` çalıştır. Sonraki gösterimlerde yukarıdaki tek komut yeterlidir.

## Hocaya nasıl gösterilir?

| Örnek | Önce hangi panel? | Ne anlatılır? |
|---|---|---|
| 1. `delivery_area_1l` | **Left camera → Zoom in** | Sol görüntüye σ = 4 px Gauss bulanıklığı eklendi. Kenarları yan yana göster. Sonra **Disparity** ve **Pixel changes** ile eşleştirmenin nerelerde iyileştiğine bak. |
| 2. `playground_1l` | **Right camera → Zoom in** | Sağ görüntüye σ = 30 yoğunluk seviyesinde Gauss gürültüsü eklendi. Gürültü azalırken komşu nesnelerin ayrıntısını ve geçerli disparite kapsamını incele. |
| 3. `electro_1l` | **Left camera**, ardından **Right camera** | İki görüşe de 6 px yarıçaplı disk bulanıklığı eklendi. İki kamera da ayrıntı kaybeder. Bu karede Bad-2 çok az yükselir. |

**Bad-2** referans disparitesi bilinen sol pikseller üzerinden hesaplanır. Eksik tahminler ve referanstan mutlak farkı **2 pikselden büyük** tahminler hatalı sayılır. Yüzde puan değişimi iki hata oranının farkıdır. Kapsama, aynı referans alanında geçerli tahmin üretilebilen piksel oranıdır. Yalnızca görsel karşılaştırmada uç değerler renk skalasının yüzde 99’luk sınırında doyurulur. Hesaplama özgün çözünürlüktedir.

Örneğin sol kameranın bulanık olduğu çiftte aynı 344.671 etiketli piksel üzerinde hatalı tahmin sayısı 188.264’ten 60.940’a iner. Hata oranının %54,62’den %17,68’e düşmesi **36,94 yüzde puanlık** farktır (*Absolute change*). Başlangıçtaki hata sayısına göre **%67,63 azalma** vardır (*Relative change*). Haritada 128.862 piksel düzelirken 1.538 piksel yeni hataya dönüşür. Bu yüzden toplamda 127.324 daha az hatalı piksel vardır.

## Dosyalar ve tekrar üretim

- [demo.py](demo.py) veriyi yükler, sürümü doğrulanmış depodan MGSR’yi çağırır, ham/onarılan çiftlere aynı **final_gray** eşleyicisini uygular ve sonuçları sayfaya gömer.
- [ornekler](ornekler) altında her sahnenin `sol.png`, `sag.png` ve `referans.npz` dosyası bulunur. PNG’ler **algoritmaya giren** görüntülerdir. NPZ’deki `disparity` anahtarı özgün ETH3D sol referansını piksel biriminde saklar. Etiketsiz pikseller NaN’dır.
- [sayfa.html](sayfa.html) sunum şablonudur. Gösterim için açılacak dosya [MGSR_Demo.html](MGSR_Demo.html) dosyasıdır.
- Görüntüler, proje karşılaştırmasındaki ETH3D bozulma üreticisiyle `seed=19631` kullanılarak bir kez hazırlandı. Piksel dizilerinin ve etiketlerin kimlikleri `karsilastirma/results/ortak_test/recep_final_pairs.csv` içindeki aynı sahne, seviye ve kamera tarafına karşı doğrulandı. MGSR’ye bozulmanın türü ve tarafı verilmez. Her canlı koşuda onarım ve metrikler yeniden hesaplanır. Proje karşılaştırmasındaki 594 çift/koşulun üç seçilmiş örneği gösterilir.
- Yeni hesaplamayı tarayıcı açmadan saklamak için `.\.venv\Scripts\python.exe .\demo_mgsr\demo.py --no-browser --output .\runs\MGSR_Demo.html` çalıştır.

## Veri kaynağı ve atıf

Görüntü ve referansların kaynağı [ETH3D iki görüntülü stereo veri kümesi](https://www.eth3d.net/datasets#low-res-two-view) eğitim bölümüdür. T. Schöps, J. L. Schönberger, S. Galliani, T. Sattler, K. Schindler, M. Pollefeys ve A. Geiger, *A Multi-View Stereo Benchmark with High-Resolution Images and Multi-Camera Videos*, CVPR 2017. [ETH3D](https://www.eth3d.net/) veriyi [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) ile yayımlar. Bu klasörde verilen görüntüler, değiştirilmiş görüntüler, referans verileri ve bunlardan türetilen görseller aynı lisans kapsamındadır. Özgün çekimlerden farklar yukarıdaki tabloda belirtilmiştir. Referans dosyası PFM’den kayıpsız NPZ biçimine dönüştürülmüştür.

MGSR’nin kaynak kodu ve deney tanımları [Recep Takak, Stereo-Restore, sürüm 1133b28](https://github.com/RecepTakak/Stereo-Restore/tree/1133b28d6189092ec4778c53e69c2a5e4ac4c401) arşivinden gelir. Betik proje içindeki doğrulanmış arşivi ve mevcut SGBM kodunu kullanır.

