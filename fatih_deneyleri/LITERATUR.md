# Stereo onarımında yöntem seçimi

Karşı kameradan ayrıntı aktarımı için iki ayrı varsayım gerekir. Önce aynı yüzey iki görünümde eşleşmelidir. Ardından donör görüntü, hedefte kaybolan ayrıntıyı taşımalıdır. Pozlama dengesizliği ilk varsayımı, iki kameranın da bulanık olması ikinciyi bozabilir. Aşağıdaki çalışmalar bu iki sorunu ve disparite hesabından sonra kalan hataları farklı aşamalarda ele alıyor.

| Çalışma | Araştırmacılar ne yaptı? | Ders projesine uygulaması |
|---|---|---|
| Hirschmüller ve Scharstein, TPAMI 2009 | Gerçek ve yapay pozlama, aydınlatma ve gürültü farklarında eşleşme maliyetlerini karşılaştırdılar. Census, inceledikleri koşullar genelinde güçlü sonuç verdi. | Piksellerin parlaklığını eşlemek bir müdahaledir. Parlaklık sıralamasına dayalı bir maliyetle eşleşmek ikinci bir müdahaledir. Mevcut pozlama düzeltmesini sabit SGBM ile ölçerek birincinin katkısı ayrılabilir. [Makale](https://doi.org/10.1109/TPAMI.2008.221) |
| Zhuo ve Sim, Pattern Recognition 2011 | Görüntüyü bilinen Gaussian çekirdeğiyle yeniden bulanıklaştırıp ilk ve ikinci görüntünün kenar gradyan oranından odak bulanıklığını kestirdiler. | Sobel ve Gaussian bilgisiyle, aynı nesnenin iki bakışından hangisinin daha keskin olduğunu sınayabiliriz. Düz duvarda düşük gradyan tek başına bulanıklık kanıtı vermez. Projede göreli bulanıklık puanını optik çekirdek genişliğinden ayrı yorumlamak gerekir. [Makale](https://doi.org/10.1016/j.patcog.2011.03.009) |
| Jiao ve ark., IJCV 2017 | Stereo çiftte ortak yapıları gürültü gidermede kullandılar. Gürültüye dayanıklı eşleşme maliyetiyle birden çok ölçekte onarım ve dispariteyi yinelediler. | Bizim tur sayısı deneyimiz sabit SGBM ile aktarımı tekrarlar. Her turda eşleştiricinin, ilk görüntülerin ve bozulma örneğinin sabit tutulması gelişmenin hangi turda kaybolduğunu gösterir. [Makale](https://doi.org/10.1007/s11263-017-1015-9) |
| Ma ve ark., ICCV 2013 | Kılavuz görüntünün yapısını dikkate alan ağırlıklı medyanı disparite haritasının iyileştirilmesinde kullandılar ve sabit zamanlı bir filtre geliştirdiler. | Final klasöründeki ek deneyde ham SGBM çıktısındaki aykırı değerleri bu fikirden esinlenen küçük bir filtreyle düzeltiyoruz. Aşağıda özgün makale ile bizim uygulama arasındaki tasarım farkları verildi. [Makale](https://www.cv-foundation.org/openaccess/content_iccv_2013/html/Ma_Constant_Time_Weighted_2013_ICCV_paper.html) |
| Bartolomei ve ark., Stereo Anywhere, CVPR 2025 | Stereo geometriyle tek kameralı temel derinlik modelinin ipuçlarını iki dalda birleştirdiler. Zorlu koşulları Booster ve MonoTrap gibi kümelerde değerlendirdiler. | Tekrarlı doku, yansıma ve şeffaflık için karşı kameradan doğrudan ayrıntı almak risklidir. Gelecekte hazır ağ ile ham ve onarılmış girdiler aynı çiftlerde denenebilir. Bu makalenin yayımlanmış ağ sonucu ile bizim SGBM ön işlemi ayrı deney koşullarıdır. [Yazarların proje sayfası](https://stereoanywhere.github.io/) |

## Uygulanan ek yöntem: disparitede görüntü kılavuzlu ağırlıklı medyan

[ek_yontem.py](ek_yontem.py) içindeki `edge_weighted_median(left, disparity)` ham sol görüntüyü ve SGBM'nin piksel biriminde hesapladığı sol dispariteyi alır. Bu yöntem stereo görüntüleri değiştirmeden son haritadaki tekil aykırı tahminleri düzeltir. Böylece görüntü restorasyonunun kazancı ile son haritaya filtre uygulamanın kazancı ayrı ölçülebilir.

1. Geçerli her merkez pikselin 3×3 komşuluğuna bakılır. Merkezden iki çalışma pikselinden fazla farklı en az beş geçerli komşu varsa merkez adaydır. Kenardaki eksik pencere ve tahmin üretilemeyen merkezler olduğu gibi kalır.
2. Komşunun oyu uzamsal yakınlık ve gri yoğunluk farkıyla belirlenir. Yoğunluk farkının ağırlığı `exp(−(Ikomşu − Imerkez)² / (2 × 18²))` biçimindedir. Merkez, yatay/dikey ve çapraz konumların uzamsal ağırlıkları sırasıyla 1, 0,78 ve 0,61’dir.
3. Geçersiz komşuların oyu sıfırdır. Dispariteler küçükten büyüğe dizilir ve birikimli oyların yarısına ulaşılan değer seçilir. Seçilen değer mevcut tahminden iki çalışma pikselinden fazla ayrılıyorsa merkez güncellenir. Hesap yalnız başlangıç haritasından beslenir.

Örneğin düz bir yüzeyde çevredeki tahminler 8 piksel, merkez 24 piksel ise merkez 8’e dönebilir. Nesne sınırında 8 piksel veren arka plan parlakken 24 piksel veren ince nesne koyuysa, parlak arka planın oyu azalır. İnce nesne ile arka plan benzer renkteyse yanlış düzeltme hâlâ mümkündür.

Makale daha büyük desteklerde sabit zamanlı ağırlıklı filtreleme geliştirir. Bu projede 3×3 pencerede doğrudan sıralama ve aykırı değer eşiği kullanılır. Eşiğin birimi girdi ızgarasının pikselidir. Farklı çözünürlükte çalıştırıldığında düzenlenen alan değişebilir. Bu eşik değerlendirmedeki Bad-1/2/3 eşiğinden bağımsızdır.

## Sonraki araştırma deneyleri

**Bulanıklık ve görünürlük.** Solda bilinen dikdörtgene üç Gaussian genişliği ekleyerek ilk konum ve şiddet ölçümünü yaptık. Bulgular aşağıda. Takip deneyinde tarafları değiştirin, farklı maskeler ve yönlü hareket bulanıklığı da kullanın. Yalnız sağ taraf bozulduysa sağ maskeyi görünürlük denetimiyle sol referans ızgarasına taşıyın. Sağ ve solun farklı yüzeyler gördüğü pikselleri ayrı raporlayın.

**Pozlamada iki kontrol.** Aynı sahnenin gerçek farklı pozlamalı çekimlerinde sabit bir kazanç/ofset modeli ile doğrusal olmayan fakat monoton bir parlaklık eğrisini karşılaştırın. İki modeli aynı güvenilir eşleşmelerden kestirin, doygun pikselleri uyumdan çıkarın. Düzeltme için kullanılan eşleşmelerden ayrı uzamsal bloklarda fotometrik hatayı ve sabit SGBM hata oranını ölçün. Referans disparite model uyumunda kullanılmaz.

**Gerçek düşük ışıkta aktarım.** DSEC için RGB kameraların doğrultulmuş sol/sağ görüntülerini ve sol RGB kamerasına ait `disparity_image` haritasını kullanın. Karelerle etiketleri zaman damgalarından eşleyin. 16 bit etikette 0 referansı olmayan pikseli gösterir; pozitif değerleri 256'ya bölün. Sürüşleri geliştirme ve değerlendirme arasında ayırın. RGB koordinatlarında hesaplanan bu deneyin sonucu, sol olay kamerası ızgarasında puanlanan resmi yarışma tablosuna doğrudan yerleştirilemez. [Veri biçimi](https://dsec.ifi.uzh.ch/data-format/) · [Resmi değerlendirme](https://dsec.ifi.uzh.ch/uzh/disparity-benchmark/)

## Karşılaştırma nasıl okunmalı?

Ham SGBM ve ilgili yöntem aynı görüntü çiftini, aynı çözünürlükte, aynı arama genişliği ve referans maskesiyle görmeli. Etiket olup tahmin gelmeyen pikseli başarısız sayın. Sahne başına Bad hata yüzdesini, geçerli tahmin oranını, ortak geçerli alandaki hatayı ve çalışma süresini birlikte inceleyin. Örneğin ağırlıklı medyan geçersiz alanı doldurmadığı için bu yöntemin kapsamı ham SGBM ile eşit olmalıdır. Aynı sahnenin yapay türevlerini bağımsız sahneler olarak saymak ve farklı veri kümelerinden alınmış hata yüzdelerini doğrudan sıralamak yanıltıcıdır.

## Mekanizma denetiminde ölçülenler

`final` klasöründe `python -m fatih_deneyleri.onarim_tanisi` komutuyla çalıştırılan [onarim_tanisi.py](onarim_tanisi.py), beş etiketli kümenin her birinden iki gerçek stereo çifte sabit tohumla müdahale eder. Çalışma genişliği en çok 384 pikseldir. Her satır aynı 10 çiftin sahne düzeyindeki oranlarının aritmetik ortalamasıdır. Aynı fotoğrafın doğal kamera farkları ve optik bulanıklığı korunur.

| Sola eklenen Gaussian σ, çalışma pikseli | ROI içinde seçim | ROI dışında seçim | Seçilen ROI piksellerinde σ tam isabeti | Bölgesel Bad değerinde iyileşen sahne |
|---|---:|---:|---:|---:|
| 0,0 (kontrol) | %1,85 | %0,69 | Uygulanmaz | 2/10 |
| 0,8 | %36,82 | %0,84 | %90,25 | 5/10 |
| 1,5 | %55,76 | %1,04 | %84,68 | 9/10 |
| 2,5 | %41,60 | %1,03 | %64,64 | 10/10 |

Yoğun bulanıklıkta model tüm bozuk alanın yarısından azını seçiyor. Seçilen bölgelerde sağdan doku taşımak yine de 10/10 sahnenin bölgesel Bad oranını azaltıyor. Yalnız seçilmiş piksellerde hesaplanan şiddet doğruluğunun tüm bozuk alanın doğruluğu olarak yorumlanmaması gerekir. Deneyde yapay σ değerleri yöntemin üç adayından seçildi. Ara değerler ve gerçek hareket bulanıklığı ek doğrulama gerektirir.

| Sağ kameraya uygulanan yoğunluk dönüşümü | İdeal ters kazanç / ofset* | Uygulanan ortalama kazanç / ofset | Kabul | GT ile hizalanmış gri seviye farkı, önce → sonra |
|---|---:|---:|---:|---:|
| Değişiklik yok | 1 / 0 | 0,99 / −0,17 | 3/10 | 4,89 → 3,89 |
| 0,65 × I + 10 | 1,54 / −15,38 | 1,42 / −11,90 | 8/10 | 31,58 → 4,08 |
| 1,35 × I − 12 | 0,74 / 8,89 | 0,76 / 8,09 | 9/10 | 24,72 → 4,36 |

\* İdeal ters dönüşüm, kırpma ve yuvarlama öncesi müdahaleyi geri alan teorik değerdir. Gerçek çiftte kameraların başlangıç aydınlığı ve cevabı zaten farklı olabilir. Uygulanan katsayıların ortalamasına reddedilen sahnelerdeki kimlik dönüşümü de dahildir.

32 piksellik uzamsal blokların dörtte biri, fotometrik katsayıların kestiriminden ve kabul denetiminden ayrıldı. Tablodaki fark, ayrılan sol piksellerin gerçek dispariteyle sağ görüntüye izdüşürülmesiyle hesaplandı. Doygun girişler ve aynı sağ konuma düşen daha gerideki yüzeyler elendi. Önce her sahnede mutlak farkın medyanı, sonra 10 medyanın ortalaması alındı. Temiz kontrolün 3/10 çiftinde yerleşik kamera farklarına müdahale edildi. Sağ görüntünün ilk hâline göre medyan sapma 0'dan 1,40'a çıktı. Sayısal katsayıların tam doğruluğunu, kameralar arası uyumdaki artışı ve sağlam görüntüye yapılan müdahaleyi bu nedenle ayrı izliyoruz. [Sahne bazında bulanıklık sonuçları](results/onarim_tanisi_bulaniklik.csv) · [Sahne bazında pozlama sonuçları](results/onarim_tanisi_pozlama.csv)
