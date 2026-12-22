# MGSR sınıf demosu

Bu demo altı hazır stereo çifti Recep Takak’ın dondurulmuş `field15b` sürümünden geçirir. **Photos** görünümünde üst sırada sol ve sağ fotoğraf, altlarında onarılmış halleri bulunur. **Distance maps** sol fotoğrafın ve uzaklık haritasının önceki ve sonraki halini, **What changed** düzelen ve bozulan pikselleri gösterir. Dört panel ekranı doldurur. Bunun için fotoğrafların kenarı kesilebilir. Hata her zaman fotoğrafın tamamı içindir. Fotoğraflar ve referans etiketleri bu klasördedir. Koşu sırasında internet bağlantısı gerekmez.

## Tek komutla çalıştırma

VS Code’da depo kökünü aç. PowerShell terminalinde aşağıdaki komutu çalıştır.

```powershell
.\.venv\Scripts\python.exe .\fatih_deneyleri\demo_mgsr\demo.py
```

Betik altı çifti yeniden işler (yaklaşık 10 saniye). Tamamlandığında varsayılan tarayıcıda **MGSR_Demo.html** açılır. Tarayıcı otomatik açılmadığında dosyayı doğrudan açabilirsin. Projeyi taşıdığında `demo_mgsr`, `fatih_deneyleri` ve `karsilastirma` klasörleri `final` içinde yan yana durmalı.

Hazır gösterim için [MGSR_Demo.html](MGSR_Demo.html) dosyasını aç. Bu tek HTML, son koşunun bütün görsellerini içerir. Tarayıcı düğmeleri ve yakın plan görünümü çevrimdışı da çalışır.

Yeni bir bilgisayarda projenin Python ortamı henüz kurulmamışsa, depo kökünde bir kez `py -3.13 -m venv .venv` ve ardından `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` çalıştır. Sonraki gösterimlerde yukarıdaki tek komut yeterlidir.

## Hocaya nasıl gösterilir?

| Örnek | Hata | Ne anlatılır? |
|---|---:|---|
| 1. Rain and haze | %71,32 → %35,87 | Sunumdaki yol karesi. Gerçek yağmur, hasar eklenmedi. **Zoom in** ile ağaçları, sonra **Distance maps** ile yolun geri geldiğini göster. |
| 2. Dark and bright | %85,39 → %25,26 | Gerçek fotoğraflar. Sol karanlık, sağ parlak ve ışığı farklı. **Distance maps** en etkileyici görünümdür. |
| 3. Out of focus | %74,51 → %11,51 | Sol fotoğrafa 6 px yarıçaplı disk bulanıklığı eklendi. **Zoom in** ile çizgileri göster. |
| 4. Rain streaks | %73,02 → %12,54 | İki fotoğrafa farklı yağmur çizgileri eklendi. |
| 5. Noise | %79,90 → %26,67 | İki fotoğrafa σ = 30 Gauss gürültüsü eklendi. |
| 6. No help | %59,26 → %59,26 | Sınır örneği. İki fotoğraf da puslu, bu yüzden öğrenilecek net fotoğraf yok. MGSR hiçbir şeyi değiştirmez. |

İlk beşi güçlü örnekler olarak seçildi. Ortalamalar daha küçüktür ve sayfadaki **How the comparison works** bölümünde yazar. Bütün sayılar `results/development/` kayıtlarıyla aynıdır.

**Bad-2** referans disparitesi bilinen sol pikseller üzerinden hesaplanır. Eksik tahminler ve referanstan mutlak farkı **2 pikselden büyük** tahminler hatalı sayılır. Yüzde puan değişimi iki hata oranının farkıdır. Kapsama, aynı referans alanında geçerli tahmin üretilebilen piksel oranıdır. Yalnızca görsel karşılaştırmada uç değerler renk skalasının yüzde 99’luk sınırında doyurulur. Hesaplama özgün çözünürlüktedir.

## Dosyalar ve tekrar üretim

- [demo.py](demo.py) veriyi yükler, sürümü doğrulanmış depodan MGSR’yi çağırır, ham/onarılan çiftlere sunumdaki renkli SGBM’yi uygular ve sonuçları sayfaya gömer.
- [ornekler](ornekler) altında her sahnenin `sol.png`, `sag.png` ve `referans.npz` dosyası bulunur. PNG’ler **algoritmaya giren** görüntülerdir. NPZ’deki `disparity` anahtarı özgün sol referansı piksel biriminde saklar. Etiketsiz pikseller NaN’dır. Yol karelerinin lazer etiketleri seyrektir. Haritada görünsünler diye 3 × 3 piksele genişletilir. Ölçüm bundan etkilenmez.
- [sayfa.html](sayfa.html) sunum şablonudur. Gösterim için açılacak dosya [MGSR_Demo.html](MGSR_Demo.html) dosyasıdır.
- ETH3D’ye eklenen hasar, projenin hasar üreticisiyle (`tests/damage.py`, `seed=19631`) bir kez hazırlandı. MGSR’ye hasarın türü ve tarafı verilmez. Her canlı koşuda onarım ve ölçüm yeniden hesaplanır.
- `01_bulaniklik`, `02_gurultu` ve `03_odak_kaybi` önceki sürümün örnekleridir. Sayfa artık onları kullanmaz.
- Yeni hesaplamayı tarayıcı açmadan saklamak için `.\.venv\Scripts\python.exe .\fatih_deneyleri\demo_mgsr\demo.py --no-browser --output .\runs\MGSR_Demo.html` çalıştır.

## Veri kaynağı ve atıf

Yol karelerinin kaynağı [DrivingStereo](https://drivingstereo-dataset.github.io/) veri kümesidir (yarım boyut, 2018-08-17-10-29-10-228 ve 2018-10-25-08-18-12-014). G. Yang, X. Song, C. Huang, Z. Deng, J. Shi ve B. Zhou, *DrivingStereo: A Large-Scale Dataset for Stereo Matching in Autonomous Driving Scenarios*, CVPR 2019. Veri kümesinin sayfası MIT lisansını belirtir.

Kaya fotoğrafları [Middlebury 2006](https://vision.middlebury.edu/stereo/data/) kümesinden Rocks2’dir (sol: ışık 2, pozlama 1; sağ: ışık 3, pozlama 2). D. Scharstein ve C. Pal, *Learning Conditional Random Fields for Stereo*, CVPR 2007. H. Hirschmüller ve D. Scharstein, *Evaluation of Cost Functions for Stereo Matching*, CVPR 2007. Middlebury, kaynak gösterilerek kullanıma ve yayımlamaya izin verir.

Diğer görüntü ve referansların kaynağı [ETH3D iki görüntülü stereo veri kümesi](https://www.eth3d.net/datasets#low-res-two-view) eğitim bölümüdür. T. Schöps, J. L. Schönberger, S. Galliani, T. Sattler, K. Schindler, M. Pollefeys ve A. Geiger, *A Multi-View Stereo Benchmark with High-Resolution Images and Multi-Camera Videos*, CVPR 2017. [ETH3D](https://www.eth3d.net/) veriyi [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) ile yayımlar. Bu klasördeki ETH3D görüntüleri, değiştirilmiş görüntüler, referans verileri ve bunlardan türetilen görseller aynı lisans kapsamındadır. Özgün çekimlerden farklar yukarıdaki tabloda belirtilmiştir. Referans dosyası PFM’den kayıpsız NPZ biçimine dönüştürülmüştür.

MGSR’nin kaynak kodu ve deney tanımları [Recep Takak, Stereo-Restore, sürüm b5e2dc2](https://github.com/RecepTakak/Stereo-Restore/tree/b5e2dc27003729831fde913395b57aa85a61a56a) arşivinden gelir. Betik proje içindeki doğrulanmış arşivi ve mevcut SGBM kodunu kullanır.

