# BSB663 dersinden stereo projesine: hangi işlem, hangi hatayı düzeltir?

**Araştırma sorusu.** Sol kamerada bir bölgenin kontrastı azaldığında veya kenarları bulanıklaştığında, aynı SGBM ayarlarını koruyarak disparite hatasını düşürebilir miyiz? İkinci soru, kazancın sol görüntünün kendi ayrıntısını güçlendirmekten mi, sağ kamerada gerçekten görülen ayrıntıyı kullanmaktan mı geldiğidir. Bu iki soruyu ayrı deneylerle ölçüyoruz. Yeni model eğitmek gerekmiyor.

## Makaleden derse, dersten koda

| Kaynakta incelenen fikir | Ders notunda nerede?¹ | Projede nasıl sınadık? |
|---|---|---|
| Hirschmüller ve Scharstein (2009), pozlama/aydınlatma değiştiğinde eşleştirme maliyetlerinin dayanıklılığını inceliyor. Normalleştirilmiş korelasyon, Census ve arka plan çıkarma zaten literatürde ele alınmış. | Bölüm 4, parlaklık ve kontrast s. 36; Bölüm 6, şablon eşleştirme s. 74 | İki görüntüyü ayrı ayrı 9×9 komşuluğuna göre normalleştirip aynı SGBM'ye verdik. Bu, SGBM'nin maliyet fonksiyonunu NCC ile değiştirmekten farklı bir deneydir. Önceki methods.py içinde Census ayrıca ham ve CLAHE adaylarını karşılaştırır. |
| Selective-Stereo (CVPR 2024), ince sınırlar ile düz bölgelerin farklı frekans bilgilerine ihtiyaç duymasını öğrenilmiş bir güncelleme birimiyle ele alıyor. | Bölüm 6, Gaussian s. 70 ve ayrıntı maskesi s. 73; Bölüm 7, Sobel s. 83 | Gaussian ile yavaş değişen bileşeni çıkarıp ayrıntı katmanını elde ettik. Aynı piksel maskesinde sol kameranın ayrıntısı ile karşı kameranın ayrıntısını ayrı ayrı ekledik. Böylece ikinci kameranın katkısı ölçülebilir. |
| Stereo Anywhere (CVPR 2025), stereo geometri ve tek görüntüden gelen öğrenilmiş derinlik ipuçlarını birleştiriyor. Bizim aktarabileceğimiz fikir, bir ipucunun nerede güvenilir olduğuna ayrıca bakmak. | Bölüm 7, gradyan s. 82–83; Bölüm 8, ikili maske ve açma s. 94–95 | Gidiş-dönüş eşleşmesi ve Sobel enerjisiyle tek bir aktarım maskesi çıkardık. Ardından aynı yöntemi morfolojik açma ile ve açma olmadan ölçtük. Buradaki güven kuralı bizim tasarımımızdır; tek görüntü derinlik ağı kullanılmaz. |

¹ Sayfalar **BSB663_Cheat_Sheet_01-14.pdf** çalışma notunun sayfalarıdır. FoundationStereo ve Fast-FoundationStereo'yu eğitimsiz bir ders filtresine bire bir eşlemek zayıf bir benzetme olur. Bu modellerin projedeki rolü, aynı bozuk çiftte dış model olarak ölçülmektir. Hazır ağırlık ve çıkarım adımları model_gelistirme.md içinde bulunur.

## Tek bir pikseli takip ederek uygula

1. **Önce konumu bul.** Sol görüntüde sütun 120 için SGBM 12 px disparite verirse karşılık sağda 108. sütundadır. Sağdan sola hesapta bu nokta başlangıca en fazla 1 px farkla dönüyorsa aktarım için adaydır. Bir nesnenin arkasında kalan ve sağda görünmeyen bir yüzeye başka bir nesnenin dokusunu taşımak hata yaratır.
2. **Kontrast azaldıysa normalleştirmeyi dene.** Bir piksel sağda 120, yama ortalaması 100 ve standart sapması 20 olsun. Sol görüntüde pozitif doğrusal dönüşümden sonra aynı değerler 104, 94 ve 10 olsun. Her iki durumda da (piksel − ortalama) / standart sapma = 1. Kod bunu 128 + 32 × 1 = 160 olarak kodlar. Düz bölgelerde payda en az 8 alınır. Doygunluk, gürültü ve yama içinde farklı bozulmalar varsa bu eşitlik bozulur.
3. **Bulanıklık varsa keskin tarafı seç.** Sobel ile x ve y türevlerini al, gradyan büyüklüğünü 7×7 komşulukta ortala. Sağdaki enerji 10, soldaki 4 ise 10 > 5 ve 4 < 0,65 × 10 koşulları sağlanır. Sağ-sol kontrolü de geçerse piksel maskeye girer. Sabitler örnek tasarım tercihleridir. Maske deneyin gerçek bozulma konumuna erişmez.
4. **Aynı maske üzerinde iki işlemi karşılaştır.** Ayrıntı = I − Gaussian(I, σ=1,2). Sağdaki hizalanmış ayrıntı +18, soldaki +4 ise sağdan aktarım sol piksele +9; tek kamera keskinleştirmesi +2 ekler. İşaretli ayrıntı önce ±32 ile sınırlandırılır, ardından 0,5 ile çarpılır. Her iki kolun da sonunda disparite yeniden hesaplanır.
5. **Morfolojiyi maskeye uygula.** 3×3 artı biçimli elemanla erozyon ardından dilasyon yap. Açma, tek piksellik yanlış seçimleri temizleyebilir; ince bir nesnenin üzerindeki doğru seçimleri de silebilir. Bu nedenle açma uygulanmış aktarımı ham maskeli aktarımla kıyasla. Koddaki updated_pixels, aktarım için seçilen piksel sayısıdır; her seçilen pikselin değeri yuvarlamadan sonra değişmeyebilir.

## Çalıştırma

VS Code'da stereo_lab klasörünü aç. Hazır Windows ortamında önce tek sahne üzerinde dene:

```powershell
..\stereo_middlebury\.venv\Scripts\python.exe ders_deneyi.py --dataset Middlebury2014 --scene Adirondack --out results/adn_ders.csv
```

Ardından tüm veriyi çalıştır:

```powershell
..\stereo_middlebury\.venv\Scripts\python.exe ders_deneyi.py --out results/ders_deneyi.csv
```

Kodda normalize_patch kontrast işlemini, edge_energy Sobel ölçümünü, predictions ise sabit SGBM ve dört müdahaleyi içerir. CSV'de case=blur ve region=left_roi seçip aynı scene için sol_ayrinti ile sag_ayrinti satırlarının bad2_pct, mae_px ve coverage_pct değerlerini karşılaştır. Sonra yalnız yöntemi sag_ayrinti_opening olarak değiştir. Bölgesel faydanın bütün görüntüde ne kadar kaldığını görmek için region=all satırına bak.

## Ölçülen sonuçlar

Middlebury 2014'ten 3, ETH3D'den 27, KITTI 2015'ten 3 çift işlendi. Yalnız sol görüntüye yerel bozulma uygulandı. SGBM ayarları mevcut benchmark ile aynıdır. Dört koşul, beş yöntem ve iki ölçüm bölgesi toplam 1.320 satır üretir. Aşağıda aynı sol dikdörtgendeki Bad-2 (%) gösterilir. Her veri kümesinde sahneler eşit ağırlıklıdır; son ortalamada üç veri kümesine eşit ağırlık verilir. Referansı olan bir pikselde tahmin eksikse veya hata iki çalışma pikselini aşarsa Bad-2 o pikseli hata sayar.

| Sol bölge | SGBM | Yerel normalizasyon | Sol ayrıntı | Sağ ayrıntı | Sağ ayrıntı + açma |
|---|---:|---:|---:|---:|---:|
| Temiz kontrol | 10,64 | 11,20 | 10,61 | 10,63 | 10,62 |
| Gaussian bulanıklık, σ=2,5 px | 37,12 | 64,50 | 35,96 | 31,40 | 31,94 |
| Düşük kontrast, kazanç 0,35 | 39,73 | 18,53 | 40,03 | 40,93 | 40,98 |
| Gaussian gürültü, σ=35 | 28,77 | 49,13 | 28,77 | 28,77 | 28,76 |

**Yorum.** Bulanık bölgede sağ kameranın ayrıntısı, aynı maskede sol kamerayı keskinleştirmeye göre hatayı 4,56 yüzde puan daha düşürdü. Açma eklemek bu örneklemde ortalama hatayı yaklaşık 0,54 yüzde puan artırdı. Düşük kontrastta normalizasyon 21,20 puan kazandırdı; gürültüde ise belirgin zarar verdi. Tüm görüntüde kontrast deneyinin karşılığı %26,50 → %23,48, bulanıklıkta sağ ayrıntı aktarımının karşılığı %26,30 → %25,16 oldu. Sağlam bölgeler tüm görüntü ortalamasına girdiği için yerel kazanç daha küçük görünür.

**Sunumda savunulabilecek sonuç.** Bozulma türünü bildiğimiz deneylerde kontrast kaybı ile bulanıklığa farklı müdahaleler yarar sağladı. Bu çalışma görüntüye bakıp bozulma türünü otomatik seçen bir sistemi doğrulamıyor. Sabit eşikler, tek gürültü tohumu ve yapay dikdörtgen bozulma sonuçların sınırlarıdır. Gerçek pozlama farkını sınamak için normal sağ çekim ile Middlebury im1E/im1L çekimlerini ayrı koşullarda kullanmak gerekir; yukarıdaki yüzdeler o çekimlerden elde edilmedi.

## Birincil kaynaklar

- Hirschmüller ve Scharstein, *Evaluation of Stereo Matching Costs on Images with Radiometric Differences*. [TPAMI 2009](https://pubmed.ncbi.nlm.nih.gov/19574620/)
- Wang ve ark., *Selective-Stereo: Adaptive Frequency Information Selection for Stereo Matching*. [CVPR 2024](https://openaccess.thecvf.com/content/CVPR2024/papers/Wang_Selective-Stereo_Adaptive_Frequency_Information_Selection_for_Stereo_Matching_CVPR_2024_paper.pdf)
- Bartolomei ve ark., *Stereo Anywhere: Robust Zero-Shot Deep Stereo Matching Even Where Either Stereo or Mono Fail*. [CVPR 2025](https://stereoanywhere.github.io/)
