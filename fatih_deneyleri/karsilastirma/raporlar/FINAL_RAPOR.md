# Stereo görüntülerde bozulma ve disparite hatası

## On beş adaydan seçilen beş yöntem

Beş veri kümesindeki seçim deneyinde ilk iki sırayı kameralar arası pozlama farkını düzelten yöntemler aldı. Sonraki üç sıra, karşı kameradan ayrıntı aktarımının bir, iki ve üç tur çalıştırılan sürümlerine ait. Bu üç sürüm aynı yöntemin tur sayısını sınar.

| Sıra | Yöntem | Bad-k sırası | Kapsama sırası | MAE sırası | Ortalama sıra |
| --- | --- | --- | --- | --- | --- |
| 1 | Pozlama + bulanıklık | 4,57 | 3,67 | 4,10 | 4,11 |
| 2 | Pozlama düzeltmesi | 4,53 | 5,13 | 4,33 | 4,67 |
| 3 | 1. tur aktarım | 7,80 | 5,43 | 8,17 | 7,13 |
| 4 | 2. tur aktarım | 7,90 | 5,17 | 8,73 | 7,27 |
| 5 | 3. tur aktarım | 8,13 | 4,57 | 9,17 | 7,29 |

Tablodaki sayılar sıra ortalamasıdır. Küçük değer daha iyi sırayı gösterir. Hata yüzdesi (Bad-k), referans disparitesi bilinen pikseller içinde eşik üstünde hata veren veya boş kalanların payıdır. Kapsama, aynı piksellerin ne kadarına geçerli tahmin üretildiğini gösterir. MAE ise geçerli tahminlerin referanstan ortalama mutlak uzaklığıdır.

### Seçim nasıl yapıldı?

460 çiftin her biri altı koşulda işlendi. Ham SGBM dâhil 15 aday ile toplam 41.400 çift/koşul/yöntem ölçümü elde edildi. Temiz ve genel pozlama koşullarında tüm kare, bulanıklık, kontrast, gürültü ve karma bozulmada yalnızca bozuk dikdörtgen puanlandı.

Önce her veri kümesi ve koşulda sahnelere eşit ağırlık verildi. 15 yöntem, düşük Bad-k, yüksek kapsama ve düşük geçerli MAE için ayrı ayrı sıralandı. Eşitliklerde paylaşılan sıraların ortalaması kullanıldı. Beş küme × altı koşul × üç ölçütün 90 sırası eşit ağırlıkla birleştirildi. İlk beş bu seçim deneyine özgüdür. Aynı sahnelerden türetilen bozulmalar bağımsız sahne sayısını artırmaz.

15 adayın tam sırası ve üç ölçütün ayrıntıları [yontem_siralamasi.csv](../../fatih_deneyleri/results/yontem_siralamasi.csv) dosyasındadır.

## Beş yöntem Recep’in özgün deneylerinde ne kadar hata yaptı?

Beş yöntem, arşivdeki ölçümlerle eşleşen 621 çift/koşulda çalıştırıldı. Aşağıdaki yüzdeler tüm görüntüde Bad-2 hatasıdır. Geçerli referans disparitesi olan bir pikselde mutlak hata iki pikseli aşarsa veya tahmin eksikse piksel hatalı sayılır. Önce her çiftin hata yüzdesi hesaplandı, ardından çiftler eşit ağırlıkla ortalandı. Küçük değer daha iyidir.

| Veri / grup | Çift | Poz. + bul. | Poz. | 1 tur | 2 tur | 3 tur |
| --- | --- | --- | --- | --- | --- | --- |
| ETH3D | 594 | 47,17 | 47,54 | 47,51 | 46,74 | 46,23 |
| Middlebury 2014 Perfect | 3 | 35,10 | 35,06 | 35,83 | 36,12 | 36,31 |
| Middlebury 2021 | 24 | 38,18 | 38,05 | 38,64 | 39,02 | 39,27 |

Poz. + bul. pozlama düzeltmesi ile bulanıklık kestirimine dayalı aktarımı, Poz. yalnızca pozlama düzeltmesini gösterir. Son üç sütun karşı kameradan ayrıntı aktarımının bir, iki ve üç turunu gösterir. Sayılar yüzde hatadır.

### Aynı girdilerde Recep’in MGSR sonucu

| Veri | Beşli içinde en düşük | Fatih % | MGSR gri % (çift) | MGSR renkli % (çift) |
| --- | --- | --- | --- | --- |
| ETH3D | 3. tur aktarım | 46,23 | 28,72 (594) | 27,43 (594) |
| Middlebury 2014 Perfect | Pozlama düzeltmesi | 35,06 | 35,50 (3) | 38,62 (3) |
| Middlebury 2021 | Pozlama düzeltmesi | 38,05 | 38,22 (24) | 40,09 (24) |

ETH3D’nin 594 çift/koşulunda beş adayın en düşük hatasını 3. tur aktarım verdi. Aynı gri eşleyicide bu kolun hatası MGSR’den 17,52 yüzde puan daha yüksek. Bu karşılaştırmada son eşleyici, girdi, maske ve hata tanımı sabittir.

Beş yöntemin son eşleyicisi gri SGBM’dir. MGSR’nin gri sütunu aynı son eşleyiciyi kullanır. Renkli sütun Recep’in özgün SGBM ayarlarını korur. Bu sütunla aradaki fark hem onarım hem de eşleyici değişimini içerir. Parantez MGSR için ölçülen çift sayısını gösterir. Çizgi, o grubun tamamını kapsayan bir eşli MGSR sonucu olmadığını gösterir. Aynı kaynak sahneler seçim verilerinde de yer alabildiğinden bu tablolar bağımsız bir genelleme testi sayılmaz.

ETH3D’de özgün kod, tohum ve koşul kullanıldı. Renkli ham SGBM için Bad-1, Bad-2, kapsama, geçerli MAE ve referans piksel sayısı arşivle karşılaştırıldı. Her ölçüde mutlak fark 0,00001’in altındaydı. Middlebury’de bu ölçüler varsayılan çekime ait arşiv satırını belirledi. ETH3D kaynak çözünürlüğünde, iki standart Middlebury serisi çeyrek ölçekte işlendi. Bad-2 eşiği kaynak görüntünün piksel biriminde uygulandı. Bu, sayısal bir yeniden üretim denetimidir. Yerel kollar arasında girdi ve maske eşitliği ayrıca SHA-256 kimlikleriyle doğrulandı.

Çift, maske ve protokol denetimleri ile tüm yöntemlerin hata yüzdeleri, kapsaması ve MAE ölçüleri [recep_final_pairs.csv](../results/ortak_test/recep_final_pairs.csv) ve [recep_final_methods.csv](../results/ortak_test/recep_final_methods.csv) dosyalarındadır.

## ETH3D çekim ve bozulma gruplarında Bad-2 yüzdeleri

Satır adları Recep’in deney kodundaki bozulma kimlikleridir. Örneğin clean bozulma eklenmemiş çekimi, defocus odak kaybını, gaussian ve impulse iki ayrı gürültü türünü gösterir. Artı işareti iki bozulmanın birlikte uygulandığını belirtir. Aynı sahneyle üretilen farklı koşullar ayrı çift/koşul olarak sayılır.

| Veri / grup | Çift | Poz. + bul. | Poz. | 1 tur | 2 tur | 3 tur | MGSR gri | MGSR renkli |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| blur | 54 | 45,48 | 45,92 | 46,20 | 45,41 | 44,83 | 28,28 | 27,22 |
| blur+gaussian | 27 | 77,11 | 77,77 | 76,29 | 73,08 | 70,23 | 48,49 | 40,41 |
| clean | 27 | 23,58 | 23,60 | 24,94 | 24,94 | 24,94 | 25,03 | 24,16 |
| defocus | 54 | 47,61 | 48,12 | 47,86 | 46,89 | 46,30 | 26,13 | 25,46 |
| defocus+impulse | 27 | 75,60 | 76,41 | 75,09 | 72,99 | 71,55 | 29,25 | 28,15 |
| droplets | 54 | 28,56 | 28,59 | 29,73 | 29,72 | 29,72 | 28,40 | 27,53 |
| droplets+flare | 27 | 29,70 | 29,72 | 30,89 | 30,90 | 30,91 | 29,03 | 27,97 |
| flare | 27 | 28,53 | 28,54 | 29,62 | 29,62 | 29,62 | 27,22 | 26,15 |
| gaussian | 54 | 58,77 | 59,92 | 58,05 | 56,44 | 55,41 | 26,74 | 25,69 |
| gaussian+impulse | 27 | 49,89 | 51,03 | 47,89 | 45,12 | 43,25 | 23,14 | 22,47 |
| impulse | 54 | 43,40 | 43,56 | 43,57 | 43,16 | 43,16 | 25,28 | 24,40 |
| rain | 54 | 60,40 | 60,55 | 60,87 | 60,64 | 60,58 | 28,78 | 27,91 |
| rain+blur | 27 | 79,45 | 79,76 | 79,47 | 79,09 | 78,69 | 40,96 | 39,16 |
| rain+droplets | 27 | 53,98 | 54,13 | 54,45 | 54,16 | 54,03 | 29,27 | 28,43 |
| spot | 27 | 23,87 | 23,90 | 25,20 | 25,20 | 25,20 | 25,07 | 24,20 |
| spot+flare | 27 | 27,54 | 27,58 | 28,75 | 28,75 | 28,75 | 27,13 | 25,96 |

Damlacık içeren dört koşul/sahne, arşivdeki yazılım ortamına dönülerek NumPy 2.2.6 ve OpenCV 4.13.0.92 ile yeniden üretildi. İki damlacık şiddeti ve iki karma koşulda 27 × 4 = 108 denemenin tamamı arşivdeki beş ölçüyle eşleşti. Kalan koşullarda NumPy 2.5.1 ve OpenCV 5.0.0.93 kullanıldı. Aynı çiftte kıyaslanan yerel yöntemler aynı sürüm ve piksel dizileriyle puanlandı. İki kütüphanenin ayrı ayrı etkisi ölçülmedi.

Temiz ETH3D grubundaki 27 çiftte pozlama + bulanıklık %23,58, MGSR aynı gri eşleyiciyle %25,03 hata verdi. Bu satırda iki kameraya da sayısal bozulma eklenmedi.

Ön işlem uygulanmayan gri SGBM, 594 ETH3D çift/koşulunda %48,77 hata verdi. Üç tur aktarımın hatası %46,23 oldu. Ham SGBM’ye göre fark -2,53 yüzde puandır.

Beş Fatih sütunu ile MGSR gri sütunu aynı SGBM eşleyicisini kullanır. MGSR renkli sütunu Recep’in özgün SGBM protokolüdür. Ortalama hata tüm geçerli referans bölgesi içindir.

Renkli MGSR’nin yerel tekrarı %27,4333, arşiv sonucu %27,4321 Bad-2 verdi. Beş onarım sonrası ölçümün tamamı 227/594 denemede tolerans içindeydi. Ham eşleyicinin 594/594 arşiv eşleşmesi onarım sonrası ölçümlerden ayrı kontrol edildi.

## Ek kontroller ve özgün çekimlerin kapsamı

Bu tabloda yerel kurulumda puanlanan ek kontroller özetlenir. E/L, iki kamera arasında farklı pozlama veya aydınlatmayla çekilmiş gerçek örnekleri içerir. Middlebury 2021’in yerel koşul deneyinde ise bozulma yazılımla eklenir.

| Veri / grup | Çift | Poz. + bul. | Poz. | 1 tur | 2 tur | 3 tur |
| --- | --- | --- | --- | --- | --- | --- |
| MB14 H, E/L ve kontrol | 5 | 44,67 | 44,65 | 46,42 | 46,70 | 46,81 |

### Yerel kontrollerde koşul başına hata yüzdesi

| Veri / grup | Çift | Poz. + bul. | Poz. | 1 tur | 2 tur | 3 tur |
| --- | --- | --- | --- | --- | --- | --- |
| MB14 H / Standart | 2 | 35,94 | 35,87 | 36,14 | 36,36 | 36,52 |
| MB14 H / Pozlama | 1 | 30,95 | 30,96 | 34,53 | 34,89 | 35,19 |
| MB14 H / Aydınlatma | 2 | 60,26 | 60,28 | 62,65 | 62,94 | 62,92 |
| MB21 / Bulanıklık | 3 | 51,76 | 52,35 | 51,71 | 51,42 | 51,36 |
| MB21 / Kontrast | 3 | 48,16 | 48,06 | 49,14 | 49,89 | 50,42 |
| MB21 / Pozlama | 3 | 43,92 | 43,86 | 47,25 | 47,73 | 48,00 |

Yukarıdaki hücreler tüm karede Bad-2 yüzdesidir. MB14 H için eşik dağıtılan H görüntüsünün pikseliyle, MB21 için kaynak pikseliyle uygulandı. Bozuk bölge içi sonuçlar [recep_ilk5_hata.csv](../results/ortak_test/recep_ilk5_hata.csv), bölge dışı sonuçlar [recep_final_methods.csv](../results/ortak_test/recep_final_methods.csv) dosyasındadır.

### Aynı çiftlerde yalnızca bozuk dikdörtgen

| Koşul | Çift | Poz. + bul. | Poz. | 1 tur | 2 tur | 3 tur |
| --- | --- | --- | --- | --- | --- | --- |
| Bulanıklık | 3 | 76,08 | 78,90 | 75,05 | 72,75 | 71,82 |
| Kontrast | 3 | 60,85 | 60,73 | 63,76 | 65,76 | 67,14 |

## Recep’in hangi arşiv satırlarına ulaşılabildi?

Arşiv satırı çekim ve koşul birleşimini sayar. Bir fiziksel sahnenin birden çok satırı olabilir. Son sütun, özgün ham eşleyicinin beş ölçüsüyle eşleşen yerel satır sayısıdır.

| Arşiv serisi | Arşivde | Yeniden işlenen | İmzası eşleşen |
| --- | --- | --- | --- |
| ETH3D etiketli | 594 | 594 | 594 |
| Middlebury 2021 aynı ayar | 355 | 24 | 24 |
| Middlebury 2014 perfect | 69 | 3 | 3 |
| Middlebury 2021 çapraz pozlama | 344 | 0 | 0 |
| Middlebury 2005/06 | 459 | 0 | 0 |
| Princeton | 2320 | 0 | 0 |
| DrivingStereo | 2000 | 0 | 0 |
| Spring | 450 | 0 | 0 |
| RobustSpring | 630 | 0 | 0 |
| StereoWaterdrop | 76 | 0 | 0 |
| ETH3D etiketsiz | 20 | 0 | 0 |

Middlebury 2021’in çoklu pozlama çekimleri ile Princeton’ın ham hava durumu çiftleri ve derinlik etiketleri yerel verilerde bulunamadı. Spring ve DrivingStereo için arşivdeki kareleri puanlamak gereken stereo görüntüler ve referanslar da eksik. RobustSpring ve StereoWaterdrop arşivlerinde R1 vekil ölçüsü, etiketsiz ETH3D’de ise referanssız kontrol bulunur.

Middlebury 2014 Perfect’te Adirondack, Playtable ve Recycle’ın standart çekimlerinde arşivdeki beş ham ölçü ile renkli MGSR Bad-2 değeri tekrar elde edildi. Arşivde 23 sahnenin her birinde standart, farklı pozlamalı ve farklı aydınlatmalı sağ çekimler bulunuyor. Bu üç sahnenin altı özel sağ çekimi ile diğer 20 sahnenin yerel girdileri eksik. Üç standart çift önceki 41 çift/koşulun da içindedir.

[recep_final_support.csv](../results/ortak_test/recep_final_support.csv) arşiv kapsamını, [recep_ilk5_hata.csv](../results/ortak_test/recep_ilk5_hata.csv) tüm kare ve varsa bozuk bölge için beş hata yüzdesini, [recep_final_methods.csv](../results/ortak_test/recep_final_methods.csv) tüm adayların Bad-2, kapsama ve MAE sonuçlarını verir.

## Önceki 15 adayın deney tasarımı ve sonuçları

### Araştırma sorusu

Bir kamerada silikleşen doku, diğer kamerada yerini koruyorsa eşleştirmeyi hangi müdahale düzeltiyor? Sabit filtreler, birkaç tur ayrıntı aktarımı, eşleşen yamalardan bulanıklık tahmini ve iki kameranın pozlamasını uyumlama aynı SGBM ile ölçüldü. Her karşılaştırmada görüntü çifti, referans haritası ve değerlendirme maskesi sabit tutuldu.

Bulanık bölgede 3. tur aktarımın ham SGBM’ye göre hata farkı -8,87 puan. Düşük kontrastta aynı aktarımın farkı +4,86, yerel normalizasyonunki -16,79 puan. Negatif değer hatanın azaldığını gösterir. Aynı müdahaleyi tüm bozulmalara uygulamak bu örneklerde kayba yol açabiliyor.

İlk beş seçilmeden önce Recep’in MGSR kodu ile 15 aday kol aynı 460 standart çiftte ve beş kümeden seçilen 25 çiftin 125 bozulma koşulunda yeniden çalıştırıldı. RAFT-Stereo’nun hazır ağırlıklarıyla aynı girdilerde ölçülen sonuçlar, yayınlardan aktarılan model sonuçlarından ayrı tablolardadır.

### Ölçüm ve örneklem

Standart çiftlerde 460 sahne/görüntü çifti, koşul deneyinde 460 kaynak çift kullanıldı. Koşul grupları aynı kaynak çiftlerden üretildi. Türetilmiş denemeler bağımsız sahne sayısını artırmaz.

| Veri kümesi | Standart çift | Koşul başına çift | Hata eşiği |
| --- | --- | --- | --- |
| Middlebury 2014 H | 15 | 15 | 2 px |
| Middlebury 2021 | 24 | 24 | 2 px |
| ETH3D | 27 | 27 | 1 px |
| KITTI 2012 | 194 | 194 | 3 px |
| KITTI 2015 | 200 | 200 | 3 px |

Disparite, bir yüzey noktasının iki kameradaki yatay konum farkıdır. Bad-x, referansı bilinen pikseller içinde mutlak hatası x özgün pikseli aşan veya geçerli tahmini bulunmayanların yüzdesidir. Kapsama ise aynı piksellerden kaçına sonlu bir tahmin verildiğini gösterir.

Çalışma genişliği en çok 384 px. Görüntüler alan ortalamasıyla ve etiketler en yakın komşuyla küçültüldü. Tahmin tekrar kaynak görüntü pikseline çevrilerek puanlandı. Gri 5×5 bloklu üç yönlü SGBM bütün kollarda sabit.

[pairs.csv](../../fatih_deneyleri/results/full/pairs.csv) çift düzeyindeki ölçümleri, [summary.csv](../../fatih_deneyleri/results/full/summary.csv) veri kümesi özetini, [diagnostics.csv](../../fatih_deneyleri/results/full/diagnostics.csv) algılama ölçülerini ve [run.json](../../fatih_deneyleri/results/full/run.json) çalışma ayarlarını içerir.

## 1. Sabit ön işlemler hangi koşulda işe yarıyor?

Bulanıklık, kontrast, gürültü ve karma koşulda yalnız sol görüntüdeki sabit dikdörtgen bozuldu. Aşağıdaki yerel skor bu dikdörtgeni ölçer. Genel pozlama koşulunda tüm sol görüntüye gamma ve ofset uygulandı. Temiz ve genel pozlama tüm görüntüde ölçüldü.

| Koşul | CLAHE | Yerel norm. | Bilateral | Keskinl. |
| --- | --- | --- | --- | --- |
| Temiz | +1,06 | +1,77 | +3,09 | -0,15 |
| Bulanıklık | +6,67 | +14,13 | +0,07 | +5,22 |
| Düşük kontrast | -7,31 | -16,79 | +10,41 | -2,44 |
| Gürültü | +5,65 | +9,26 | -0,05 | +2,93 |
| Karma bozulma | -0,87 | +2,43 | -0,82 | +1,18 |
| Genel pozlama | -0,37 | -2,28 | +4,90 | -0,99 |

Yöntem sütunlarında Δ = yöntem hatası − ham SGBM hatası (yüzde puan). Negatif değer iyileşmeyi gösterir. Önce her veri kümesinde çiftler, sonra beş küme eşit ağırlık aldı. Eşikler farklı olduğundan bu ortalama projeye özgü bir koşul özetidir.

### En düşük hatayı veren sabit işlem

Bulanıklık: Bilateral ile hata 0,07 puan arttı. Kapsama değişimi +0,53 puan.

Düşük kontrast: Yerel normalizasyon ile hata 16,79 puan azaldı. Kapsama değişimi +19,14 puan.

Gürültü: Bilateral ile hata 0,05 puan azaldı. Kapsama değişimi +0,67 puan.

Karma bozulma: CLAHE ile hata 0,87 puan azaldı. Kapsama değişimi +1,05 puan.

Genel pozlama: Yerel normalizasyon ile hata 2,28 puan azaldı. Kapsama değişimi +1,90 puan.

Sabit yöntemler iki kameraya ayrı ayrı uygulandı. CLAHE 8×8 karo ile yerel histogramı düzenler. Normalizasyon 9×9 komşuluğu kullanır. Bilateral filtre kenarı koruyarak gürültüyü, keskinleştirme bulanık bileşeni hedefler.

## 2. Aynı bölgedeki ayrıntı ve tekrarlı aktarım

Aynı piksellerde hedef kameranın kendi yüksek frekans bileşenini eklemek ile hizalanmış donör ayrıntısını eklemek karşılaştırıldı. Üçüncü kolda morfolojik açma maskenin küçük parçalarını eler. Bu tasarım keskinleştirmenin etkisini karşı kameranın verdiği ek bilgiden ayırır.

| Koşul | Kendi ayrıntısı | Karşı ayrıntı | Karşı + açma |
| --- | --- | --- | --- |
| Temiz | +0,01 | +0,04 | +0,02 |
| Bulanıklık | -0,90 | -4,99 | -4,59 |
| Düşük kontrast | +0,01 | +1,92 | +1,96 |
| Gürültü | +0,01 | +0,00 | +0,00 |
| Karma bozulma | +0,14 | -0,30 | -0,26 |
| Genel pozlama | +0,00 | +0,06 | +0,05 |

### Geometriyi güncellemenin etkisi

İlk tur düşük yerel varyanslı bölgeleri tutarlı eşleşmelerden onarır. Sonraki turlarda yeni görüntülerden disparite yeniden hesaplanır. Karşıdan taşınan ayrıntının kaynağı özgün gözlemdir.

| Koşul | 1. tur aktarım | 2. tur aktarım | 3. tur aktarım |
| --- | --- | --- | --- |
| Temiz | +0,27 | +0,47 | +0,60 |
| Bulanıklık | -6,05 | -8,01 | -8,87 |
| Düşük kontrast | +2,25 | +3,89 | +4,86 |
| Gürültü | -0,52 | -0,49 | -0,42 |
| Karma bozulma | -0,56 | -0,83 | -0,96 |
| Genel pozlama | +0,41 | +0,71 | +0,89 |

Δ yüzde puan. Bulanık bölgede donörün kendi ayrıntısına göre farkı -4,09 puan. Aynı bölgede son turun ilk tura göre farkı -2,81 puan.

## 3. Bulanıklığı bulma ve pozlamayı düzeltme

Hizalanmış 11×11 yamada donör görüntüye 0,8, 1,5 ve 2,5 çalışma pikseli Gaussian bulanıklık uygulanır. Normalleştirilmiş korelasyonu yeterince artıran ölçek, hedefte kaybolmuş olabilecek frekans bandını seçer. Destek yetersizse aktarım yapılmaz. Tahmin, iki görünüm arasındaki bağıl bulanıklığı anlatır. Doğal sahnenin mutlak lens bulanıklığını ölçmez.

Pozlama kolunda doygun olmayan güvenilir eşleşmelerden sağ gri düzeyi sola taşıyan kazanç ve ofset kestirilir. Ağır artıklar düşük ağırlık alır. Farklı uzamsal bloklarda medyan mutlak parlaklık farkı yeterince azalırsa düzeltme kabul edilir. Birleşik kolda düzeltilmiş çift üzerinden bulanıklık aranır.

| Koşul | Bulanıklık aktarımı | Pozlama | Birlikte |
| --- | --- | --- | --- |
| Temiz | +0,05 | -0,33 | -0,28 |
| Bulanıklık | -5,94 | -1,19 | -6,93 |
| Düşük kontrast | +0,05 | -1,03 | -0,97 |
| Gürültü | +0,15 | -0,61 | -0,42 |
| Karma bozulma | -0,09 | -0,26 | -0,32 |
| Genel pozlama | +0,03 | -3,71 | -3,66 |

Bozuk bölgeyi bulma başarısı, disparite hatasından ayrı ölçüldü. Aşağıda bütün görüntülerdeki seçilmiş sol pikseller toplanmıştır. Kesinlik, seçilen piksellerin kaçının eklenen bozukluk içinde olduğunu; duyarlılık, bu bozukluk içindeki piksellerin ne kadarının seçildiğini gösterir.

| Bozukluk | Kesinlik % | Duyarlılık % | Dış alanda Δ (puan) |
| --- | --- | --- | --- |
| Bulanıklık | 91,27 | 51,28 | +0,06 |
| Karma bozulma | 13,93 | 0,58 | +0,08 |

Temiz bölgede doğal optik bulanıklığın gerçek etiketi yoktur. Dolayısıyla dikdörtgen dışındaki bir seçim doğal bulanıklığa da karşılık gelebilir.

## Bulanıklık genişliği ve piksel farkı doğru kestiriliyor mu?

Beş veri kümesinden ikişer gerçek çifte, düzeyi bilinen bozulmalar eklendi. Aynı görüntünün farklı sürümleri eşlendiği için bu tanı temiz koşulu da içerir. Seçilen 10 çift genel performansın bağımsız testi olarak kullanılmamalı.

| Eklenen σ (px) | İçte seçilen % | Dışta seçilen % | Seçilende doğru σ % | İyileşen çift |
| --- | --- | --- | --- | --- |
| 0,00 | 1,85 | 0,69 | — | 2 |
| 0,80 | 36,82 | 0,84 | 90,25 | 5 |
| 1,50 | 55,76 | 1,04 | 84,68 | 9 |
| 2,50 | 41,60 | 1,03 | 64,64 | 10 |

Sütunlar sahne oranlarının ortalamasıdır. Doğru σ oranı sadece bölgede seçilmiş pikseller üzerindedir. Düz alanlarda, örtülmelerde veya zayıf eşleşmede yöntem bulanıklığı tanımlamak için yeterli destek bulamayabilir.

### Hizalı piksel şiddetleri

Sağ kameraya bilinen kazanç ve ofset eklendi. Modelin eşleme katsayıları kendi stereo rehberinden kestirildi. Uydurmanın dışında bırakılan bloklarda referans dispariteyle aynı fiziksel yüzeye gidilerek iki gri değer arasındaki medyan mutlak fark ölçüldü. Rapor satırları bu medyanların sahne ortalamasıdır.

| Sağ kazanç | Ofset | Kabul | Önce (gri düzey) | Sonra |
| --- | --- | --- | --- | --- |
| 0,65 | 10,00 | 8/10 | 31,58 | 4,08 |
| 1,00 | 0,00 | 3/10 | 4,89 | 3,89 |
| 1,35 | -12,00 | 9/10 | 24,72 | 4,36 |

Temiz kontrol kazanç 1 / ofset 0 satırıdır. Referansla aynı koordinata taşınan iki kamera, bozulma eklenmeden önce de farklı parlaklık gösterebilir. Kaynaklar: [onarim_tanisi_bulaniklik.csv](../../fatih_deneyleri/results/onarim_tanisi_bulaniklik.csv) ve [onarim_tanisi_pozlama.csv](../../fatih_deneyleri/results/onarim_tanisi_pozlama.csv).

## 4. Özgün çiftlerde beş veri kümesi

Bu bölümde yapay bozulma uygulanmadı. Her satırdaki yöntem, o veri kümesinde en düşük gözlenen ortalama hatayı verdi. Aynı veride yapılan bu sıralama gelecek sahneler için doğrulanmış bir seçim kuralı oluşturmaz.

| Veri | Ham % | En düşük hatalı yöntem | Hata % | Kapsama % |
| --- | --- | --- | --- | --- |
| Middlebury 2014 H | 41,39 | Keskinleştirme | 40,52 | 77,67 |
| Middlebury 2021 | 40,84 | Pozlama düzeltmesi | 40,82 | 85,05 |
| ETH3D | 29,25 | Pozlama düzeltmesi | 28,21 | 79,66 |
| KITTI 2012 | 18,83 | Keskinleştirme | 18,56 | 86,18 |
| KITTI 2015 | 20,77 | Keskinleştirme | 20,57 | 85,21 |

### Fatih’in önceki 460 çiftlik deneyi

Önceki deney aynı beş veri kümesinin standart çiftlerini veri kümesinin çalışma çözünürlüğünde, 12 yöntemle değerlendirdi. Aşağıdaki eski puanlar önceki karşılaştırma CSV’sinden alınmıştır. Finalde çözünürlük ve aday yöntemler değiştiğinden sayısal farkı yalnız algoritmaya bağlayamayız.

| Veri | Çift | Ham % | Önceki en iyi yöntem | Hata % |
| --- | --- | --- | --- | --- |
| Middlebury 2014 H | 15 | 37,63 | Ham / CLAHE aday seçimi | 35,81 |
| Middlebury 2021 | 24 | 40,31 | Bilateral | 37,92 |
| ETH3D | 27 | 28,90 | Bilateral | 27,44 |
| KITTI 2012 | 194 | 19,91 | Ham / CLAHE aday seçimi | 19,10 |
| KITTI 2015 | 200 | 21,09 | Ham / CLAHE aday seçimi | 20,57 |

KITTI 2015 için yayında RAFT-Stereo %5,44, Stereo Anywhere %3,93 Bad-3 bildiriyor. Bu değerler yayın protokolüne aittir. RAFT-Stereo’nun aynı girdilerdeki yerel çıkarımı, ortak test bölümünde ayrıca verildi. [Stereo Anywhere, Tablo 2](https://arxiv.org/html/2412.04472v2#S5.T2)

Önceki 33 çiftlik yerel deneyde bulanık bölgede sağdan aktarım %31,40, solun kendi ayrıntısı %35,96 hata verdi. Düşük kontrastta 9×9 normalizasyon %39,73’ü %18,53’e indirdi. Bu sonuçlar [onceki_33_cift.csv](../../fatih_deneyleri/results/archive/onceki_33_cift.csv) dosyasındadır. Önceki deneyde hata eşiği çalışma görüntüsünde 2 pikseldi. 460 çiftlik eski tarama [onceki_460_cift.csv](../../fatih_deneyleri/results/archive/onceki_460_cift.csv) dosyasındadır.

## Recep’in sonuçları aynı soruya ne söylüyor?

MGSR (field15b) sensör ve bulanıklık kestirimleri, iki yönlü rehber eşleşme, ayrıntı aktarımı ve fotometrik kalibrasyonla iki renkli görüntü üretir. Aşağıdaki yüzdeler Recep’in arşivindeki test kayıtlarındandır. Kendi renkli SGBM’si, arama ayarları, giriş ölçeği ve referans maskesi üzerinden hesaplanmıştır.

| Recep’in arşiv grubu | Çift | Ham Bad-2 % | MGSR Bad-2 % |
| --- | --- | --- | --- |
| Princeton, gündüz tek bozuk | 760 | 65,24 | 52,38 |
| Princeton, gece tek bozuk | 760 | 81,39 | 80,78 |
| Princeton, iki kamera aynı kötü hava | 760 | 69,77 | 69,77 |
| Princeton, iki kamera açık hava | 40 | 43,87 | 43,87 |
| Middlebury 2021, farklı pozlama | 344 | 73,96 | 61,19 |
| Middlebury 2021, aynı pozlama | 355 | 57,90 | 57,70 |

Princeton’daki iki fiziksel test sahnesi birçok çekim ve hava durumu kombinasyonu sağlar. Middlebury’de 344 farklı pozlama çifti 11 fiziksel sahnenin 24 bakışından gelir. En belirgin kazanç tek kameranın gündüz bozulduğu veya iki kameranın pozlamalarının ayrıştığı koşullarda görülür.

Recep’in geliştirme deneyinde 63 gürültülü çiftte ikinci onarım turu hatayı %62,13’ten %62,55’e çıkardı. Başka bir geliştirme deneyinde, 169 gürültülü çiftte bağımsız filtreleme %71,00, iki kameradan aktarım %62,88 hata verdi. Bu iki sonuç, karşı kameranın varlığının ve işlemi tekrarlamanın katkısını ayrı kontrollerle ölçmenin gerekçesidir.

Kaynak arşivini edinme bilgileri için [README.md](../references/README.md) dosyasına bakın. Arşivdeki docs/EXPERIMENTS.md, docs/PROTOCOL.md ve results/hidden/ altındaki Princeton, cross ve m2021 field15b CSV’leri kullanıldı.

## İlk aday taramasında 41 çift/koşul üzerinde MGSR ve SGBM

MGSR’nin özgün görüntü onarımı 41 yerel çift/koşulda yeniden çalıştırıldı. Aşağıdaki dört yöntem aynı sol referansla ve aynı gri, üç yönlü SGBM ile puanlandı. Arşivdeki renkli SGBM protokolünün sonuçları ayrı tutuldu.

| Veri | Çift | Ham % | MGSR % | Bulan. aktarım % | Pozlama % |
| --- | --- | --- | --- | --- | --- |
| 2021, standart | 24 | 38,10 | 38,22 | 38,23 | 38,05 |
| 2014, standart | 3 | 35,50 | 35,50 | 35,55 | 35,06 |
| 2014 H, E/L ve kontroller | 5 | 46,05 | 45,51 | 46,03 | 44,65 |
| 2021, yapay bozulma | 9 | 49,02 | 48,44 | 48,89 | 48,09 |

### Üç sahnede ortak bozulma deneyi

| Koşul | Bölge | Çift | Ham % | MGSR % | Birleşik % |
| --- | --- | --- | --- | --- | --- |
| Bulanıklık | Bozuk bölge | 3 | 78,90 | 78,91 | 76,08 |
| Bulanıklık | Tüm kare | 3 | 52,35 | 52,98 | 51,76 |
| Düşük kontrast | Bozuk bölge | 3 | 60,73 | 60,73 | 60,85 |
| Düşük kontrast | Tüm kare | 3 | 48,06 | 48,06 | 48,16 |
| Genel pozlama | Tüm kare | 3 | 46,64 | 44,27 | 43,92 |

Üç sahnenin bulanık bölgesinde üçüncü tur aktarım %71,82, karşı ayrıntı %75,24 hata verdi. Kontrast kaybında yerel normalizasyon %49,37; genel pozlamada yalnız kazanç/ofset düzeltmesi %43,86. Her koşulda yalnız üç sahne bulunduğu için bu sıralama dar örnekleme aittir.

Yapay bulanıklık ve kontrastın bozuk bölgesindeki sonuçlar tüm görüntüye göre daha büyük değişim gösterebilir. Middlebury 2014 H grubunda iki standart kontrol ve üç gerçek E/L çifti vardır. E farklı pozlama, L farklı aydınlatma demektir. Ölçü 2014 H pikselidir; farklı çözünürlük ve maske nedeniyle buradaki 24 standart 2021 çifti eski 344 farklı pozlamalı çiftin yerini tutmaz.

Çift ölçümleri [recep_local_pairs.csv](../results/recep_local_pairs.csv), grup ölçümleri [recep_local_summary.csv](../results/recep_local_summary.csv), arşiv değerleri [recep_arsiv.csv](../results/recep_arsiv.csv) dosyasındadır. Eşli yerel koşulun rengi ve piksel eşiği raporda belirtilen protokole aittir.

Önceki 41 çift/koşul da özgün okuyucudan yeniden kuruldu. 53 olgu/bölge için görüntü, referans ve maske kimlikleri kaydedildi ve 954 eski yöntem/ölçüm kaydı yeniden hesaplanan değerlerle karşılaştırıldı. Bozuk alanı ve çevresini ayrıca puanlamak yeni sahne eklemez.

[onceki_41_manifest.csv](../results/ortak_test/onceki_41_manifest.csv) önceki eşli deneyin denetim kaydıdır. Tekil arşiv imzası kontrolü Recep’in eski benchmark satırlarını kapsar. Yeni SHA-256 özetleri ise ortak yerel girdilerin izlenmesini sağlar.

## Ortak test görüntüleri, referanslar ve maskeler

Recep’in dondurulmuş MGSR sürümü ve Fatih’in 15 kolu aynı 460 standart çiftte yeniden çalıştırıldı. Bu bölümde temiz koşul, görüntülere deney amaçlı ek bozulma uygulanmadığı anlamına gelir. Her çift için sol ve sağ girdi, referans disparite ve puanlama maskesi ayrı ayrı SHA-256 ile tanımlandı. İki yöntemin ayrı kopyalarla aldığı girdiler aynı içeriğe sahip. Onarımdan çıkan görüntülerin farklı olması deneyin amacıdır.

Her iki uygulamada çalışma genişliği en çok 384 piksel. MGSR çıktısı ve Fatih’in yöntemleri aynı gri, üç yönlü, 5×5 SGBM ile ölçüldü. Sonlu, pozitif ve 5.000 pikselin altındaki referanslar değerlendirildi. Eksik tahmin hata sayıldı. Paydada her yöntem aynı referans piksellerini kullandı. Her çiftin yüzde hatası önce ayrı hesaplandı, sonra veri kümesinde çiftler eşit ağırlıkla ortalandı.

### Yazarların yayımladığı sayılar ve bu bilgisayardaki deney

İlk iki sonuç sütunu ortak yerel çalıştırmadır. Son iki sütun Bartolomei ve arkadaşlarının hedef veri üzerinde ek eğitim yapmadan değerlendirdiği modellerin yayımlanmış All skorlarıdır. Seçilen yerel kollar için tam döküm izleyen tabloda yer alır. Tüm hücreler hata yüzdesidir.

| Veri | Çift | Ölçü | Ham SGBM | MGSR | RAFT¹ | Stereo Anywhere¹ |
| --- | --- | --- | --- | --- | --- | --- |
| Middlebury 2014 H | 15 | Bad-2 | 41,39 | 41,19 | 11,15 | 6,96 |
| Middlebury 2021 | 24 | Bad-2 | 40,84 | 40,84 | 12,05 | 7,97 |
| ETH3D | 27 | Bad-1 | 29,25 | 29,27 | 2,59 | 1,66 |
| KITTI 2012 | 194 | Bad-3 | 18,83 | 20,83 | 4,80 | 3,90 |
| KITTI 2015 | 200 | Bad-3 | 20,77 | 24,81 | 5,44 | 3,93 |

¹ Yayımlanmış değerler. Makale Middlebury 2014 H, Middlebury 2021, ETH3D ve KITTI’nin etiketli gerçek çiftlerinde aynı eşik adlarını kullanır. Çalışmamız 384 piksele küçültür. Yazarların görüntü baytları, maskesi ve seyrek tahmin davranışı bizim kayıtlarımızla bire bir doğrulanmadı. Yayının RAFT satırı, yazarların RAFT-Stereo değerlendirmesidir. [Bartolomei ve ark., §5.2 ve Tablo 2](https://arxiv.org/html/2412.04472v2#S5.T2)

Örneğin Adirondack çifti için kaynaklar im0.png, im1.png ve disp0GT.pfm dosyalarıdır. Aynı kayıt, üç dosyanın özgün baytlarını, işlenen görüntüleri ve puanlanan maskeyi tek bir çift kimliğine bağlar. KITTI’de görüntü ve referans için aynı yola ait kare kimliği kullanılır. Veri sağlayıcılarının yerelde etiketleri açık bölümleri bu çalışmada test amaçlı kullanıldı. Bunlar gizli test sunucusuna gönderilmiş sonuçlar değildir.

[source_manifest.csv](../results/ortak_test/source_manifest.csv) 1.380 kaynak görüntü ve etiket kaydını, [manifest.csv](../results/ortak_test/manifest.csv) 460 çalışma çiftini, [run.json](../results/ortak_test/run.json) ise kullanılan kod sürümlerini tanımlar. [fatih_recep_makaleler.csv](../results/ortak_test/fatih_recep_makaleler.csv) her Fatih kolunu, eşlenmiş MGSR sonucunu ve ilgili yayın değerlerini aynı satırda verir.

## Her final yönteminin aynı çiftlerdeki hatası

Her sütunda aynı çiftlerin sonuçları bulunur. Birinci satır Recep’in MGSR çıktısıdır. İzleyen satırlar Fatih’in sabit SGBM başlangıcını ve koddaki adlarıyla tüm yöntemleri verir. Küçük değer daha iyidir.

Çift başına değişimler ve kapsama oranları [pairs.csv](../results/ortak_test/pairs.csv) ve [summary.csv](../results/ortak_test/summary.csv) içinde kayıtlıdır.

| Yöntem | MB14 H | MB21 | ETH3D | KITTI12 | KITTI15 |
| --- | --- | --- | --- | --- | --- |
| Recep · mgsr | 41,19 | 40,84 | 29,27 | 20,83 | 24,81 |
| raw | 41,39 | 40,84 | 29,25 | 18,83 | 20,77 |
| clahe | 41,43 | 43,34 | 31,66 | 18,98 | 20,99 |
| normalize | 42,03 | 44,92 | 31,80 | 19,43 | 21,73 |
| bilateral | 45,87 | 45,03 | 31,51 | 21,13 | 22,99 |
| unsharp | 40,52 | 40,89 | 29,79 | 18,56 | 20,57 |
| transfer_1 | 41,78 | 41,46 | 29,47 | 18,87 | 20,82 |
| transfer_2 | 42,11 | 41,89 | 29,62 | 18,93 | 20,89 |
| transfer_3 | 42,29 | 42,16 | 29,71 | 18,97 | 20,95 |
| own_detail | 41,40 | 40,88 | 29,25 | 18,83 | 20,77 |
| donor_detail | 41,45 | 40,96 | 29,26 | 18,83 | 20,77 |
| donor_opening | 41,43 | 40,92 | 29,25 | 18,83 | 20,77 |
| blur_transfer | 41,47 | 41,01 | 29,25 | 18,83 | 20,77 |
| exposure | 40,93 | 40,82 | 28,21 | 18,76 | 20,72 |
| exposure_blur | 41,00 | 40,99 | 28,22 | 18,75 | 20,73 |
| edge_median | 41,39 | 40,84 | 29,25 | 18,83 | 20,77 |

### MGSR’ye göre fark ve kapsam

| Veri | En düşük yerel hata | Δ hata (puan) | Kapsama % | MGSR kapsama % |
| --- | --- | --- | --- | --- |
| Middlebury 2014 H | unsharp | -0,67 | 77,67 | 77,96 |
| Middlebury 2021 | exposure | -0,02 | 85,05 | 85,03 |
| ETH3D | exposure | -1,06 | 79,66 | 78,94 |
| KITTI 2012 | unsharp | -2,27 | 86,18 | 86,25 |
| KITTI 2015 | unsharp | -4,25 | 85,21 | 85,22 |

Δ hata = ilgili kolun ortalaması − MGSR ortalaması. En iyi kol, ölçümden sonra küme başına seçildi. Bu özet, bozulmayı veya veri kümesini otomatik teşhis eden tek bir modelin performansını ölçmez.

Karşılaştırma bütün çiftlerde tek bir Fatih yöntemiyle sabitlendiğinde pozlama kolu MGSR’ye göre 180 çiftte daha düşük, 258 çiftte eşit, 22 çiftte daha yüksek hata üretti. Bu sayılar ortak standart çiftler içindir. Yapay pozlama değişimi uygulanan test aşağıda ayrıca incelenir.

## Aynı bozulmayı alan MGSR ve 15 aday yöntem

Beş veri kümesinden toplam 25 standart çift kullanıldı. Her çifte beş bozulma uygulandı ve iki proje aynı 125 çift/koşulu işledi. Sol görüntüdeki bozuk dikdörtgende hata ölçüldü. Tüm sol kamerayı etkileyen pozlama değişiminde ölçüm tüm kareyi kapsadı. Aşağıdaki değerler yöntemin hatasından MGSR hatasının çıkarılmasıyla elde edildi. Negatif değer Fatih’in kolunda daha az hatalı veya boş piksel olduğunu gösterir.

| Fatih’in kolu | Bulanık | Kontrast | Gürültü | Karma | Pozlama |
| --- | --- | --- | --- | --- | --- |
| raw | +0,57 | -5,99 | -1,69 | +3,01 | -1,95 |
| clahe | +8,39 | -13,57 | +3,19 | +1,89 | -2,70 |
| normalize | +15,37 | -19,71 | +6,55 | +5,73 | -3,60 |
| bilateral | +1,23 | +3,86 | -2,43 | +2,06 | +2,65 |
| unsharp | +6,79 | -7,95 | +1,25 | +4,36 | -2,96 |
| transfer_1 | -5,79 | -2,99 | -1,62 | +2,41 | -1,47 |
| transfer_2 | -7,80 | -1,14 | -1,47 | +2,07 | -1,20 |
| transfer_3 | -8,72 | -0,38 | -1,37 | +2,01 | -1,02 |
| own_detail | -0,37 | -5,83 | -1,69 | +3,21 | -1,86 |
| donor_detail | -5,16 | -3,43 | -1,70 | +2,66 | -1,82 |
| donor_opening | -5,05 | -3,43 | -1,70 | +2,76 | -1,86 |
| blur_transfer | -5,56 | -5,89 | -1,57 | +2,76 | -1,93 |
| exposure | -0,09 | -6,93 | -1,70 | +2,89 | -5,80 |
| exposure_blur | -5,90 | -6,80 | -1,46 | +2,61 | -5,76 |
| edge_median | +0,56 | -5,99 | -1,69 | +3,01 | -1,96 |

Bulanıklık koşulunda 3. tur aktarım ile MGSR arasındaki fark -8,72 puan. Fatih’in kolu 23 çiftte daha düşük, 0 çiftte aynı, 2 çiftte daha yüksek hata üretti.

Düşük kontrast koşulunda yerel normalizasyon ile MGSR arasındaki fark -19,71 puan. Fatih’in kolu 24 çiftte daha düşük, 0 çiftte aynı, 1 çiftte daha yüksek hata üretti.

Genel pozlama koşulunda pozlama düzeltmesi ile MGSR arasındaki fark -5,80 puan. Fatih’in kolu 17 çiftte daha düşük, 1 çiftte aynı, 7 çiftte daha yüksek hata üretti.

Her kümede aynı sayıda çift vardır. Kaynak görüntüye göre tanımlanan eşikler Middlebury’de 2, ETH3D’de 1, KITTI’de 3 pikseldir. Sütunlar bu eşikler altındaki eşlenmiş farkların ortalamasını verir. Çift sonuçları ve maskelerin kimlikleri [kosul_ciftler.csv](../results/ortak_test/kosul_ciftler.csv) ve [kosul_manifest.csv](../results/ortak_test/kosul_manifest.csv) dosyalarında yer alır.

## Öğrenilmiş bir modeli aynı girdilerde çalıştırma

Aşağıdaki RAFT-Stereo sonuçları yerel çıkarımdan geldi. Aynı görüntü çiftleri, aynı maskeler ve aynı Bad-k puanlayıcısı MGSR’ye ve Fatih’in tüm yöntemlerine uygulandı. Öğrenilmiş model iki renkli görüntüyü alır. Klasik kollar sonuçlarını ortak gri SGBM ile üretir. Tüm hücreler yerel Bad-k yüzdesidir.

| Yerel yöntem | MB14 H | MB21 | ETH3D | KITTI12 | KITTI15 | MB14 H tümü |
| --- | --- | --- | --- | --- | --- | --- |
| RAFT-Stereo | 21,69 | 20,78 | 11,84 | 4,79 | 9,70 | 27,38 |
| mgsr | 32,99 | 36,09 | 29,45 | 20,64 | 35,37 | 41,19 |
| raw | 32,99 | 36,09 | 29,45 | 17,08 | 18,08 | 41,39 |
| clahe | 33,04 | 39,65 | 32,97 | 17,13 | 17,93 | 41,43 |
| normalize | 35,18 | 41,66 | 33,58 | 17,78 | 18,71 | 42,03 |
| bilateral | 36,18 | 40,23 | 33,74 | 18,41 | 19,54 | 45,87 |
| unsharp | 32,49 | 36,02 | 29,76 | 16,99 | 17,96 | 40,52 |
| transfer_1 | 33,27 | 37,08 | 29,80 | 17,08 | 18,11 | 41,78 |
| transfer_2 | 33,52 | 37,71 | 30,07 | 17,10 | 18,19 | 42,11 |
| transfer_3 | 33,68 | 38,02 | 30,12 | 17,14 | 18,14 | 42,29 |
| own_detail | 33,00 | 36,18 | 29,47 | 17,06 | 18,07 | 41,40 |
| donor_detail | 33,05 | 36,27 | 29,47 | 17,11 | 18,16 | 41,45 |
| donor_opening | 33,04 | 36,22 | 29,45 | 17,12 | 18,09 | 41,43 |
| blur_transfer | 33,04 | 36,46 | 29,47 | 17,09 | 18,06 | 41,47 |
| exposure | 32,99 | 36,09 | 29,07 | 17,08 | 18,05 | 40,93 |
| exposure_blur | 33,04 | 36,46 | 29,08 | 17,09 | 18,04 | 41,00 |
| edge_median | 32,99 | 36,09 | 29,45 | 17,08 | 18,08 | 41,39 |

İlk beş veri sütununun her birinde önceden tohumla seçilmiş üç çift bulunur. Son sütun aynı çözünürlükte 15 Middlebury 2014 H çiftinin tamamını içerir. İlk sütundaki üç çift bu 15 çiftin içindedir. RAFT’ın geçerli referanstaki kapsaması grup ortalamalarında %100,00. Çıkarım, Scene Flow üzerinde eğitilmiş raftstereo-sceneflow.pth ağırlığı ve 32 güncelleme ile, en çok 384 piksel genişlikte yapıldı.

Middlebury 2014 H’de RAFT için yayımlanan %11,15 ve 15 çiftlik yerel %27,38 iki ayrı ölçümdür. Yerel değer ~384 pikseldeki ortak protokole, yayın değeri yazarların kendi testine aittir. Bu fark, model eğitiminin veya tek bir ayarın etkisini yalıtmaz.

Model kaynağı: [RAFT-Stereo, yazar deposu ve yayımlanan ağırlıklar](https://github.com/princeton-vl/RAFT-Stereo)

[raft_subset_summary.csv](../results/ortak_test/raft_subset_summary.csv) ile [raft_middlebury2014/raft_subset_summary.csv](../results/ortak_test/raft_middlebury2014/raft_subset_summary.csv) 15 adayın tümünü, MGSR’yi ve RAFT’ı içerir. Görüntü, referans ve maske kimlikleri [raft_pairs.csv](../results/ortak_test/raft_pairs.csv) ve [raft_middlebury2014/raft_pairs.csv](../results/ortak_test/raft_middlebury2014/raft_pairs.csv) dosyalarındadır. Ağırlık ve kaynak kod kimlikleri [raft_run.json](../results/ortak_test/raft_run.json) ve [raft_middlebury2014/raft_run.json](../results/ortak_test/raft_middlebury2014/raft_run.json) dosyalarındadır.

## Middlebury 2014 H üzerinde sahne sahne karşılaştırma

Shabanian ve Balasubramanian’ın Tablo 5’i 15 sahnenin ayrı Bad-2 değerini yayınlıyor. Aşağıdaki yerel koşu görüntüleri önceki 384 piksellik sınır olmadan, dağıtılan trainingH boyutunda işledi. Recep ve Fatih için girdi, maske, eşik, gri SGBM ve ortalama kuralı aynıdır. Fatih’in pozlama kolu bütün satırlarda sabit tutuldu. Her sahne için yeniden bir kazanan seçilmedi.

| Sahne | Yayın: HCS | Ham SGBM | Recep: MGSR | Fatih: pozlama |
| --- | --- | --- | --- | --- |
| Adirondack | 21,68 | 32,29 | 32,29 | 24,96 |
| ArtL | 38,65 | 45,60 | 45,60 | 40,11 |
| Jadeplant | 37,19 | 50,26 | 50,26 | 50,26 |
| Motorcycle | 21,66 | 22,47 | 22,47 | 22,47 |
| MotorcycleE | 30,07 | 37,46 | 22,22 | 25,44 |
| Piano | 35,12 | 31,05 | 31,05 | 31,05 |
| PianoL | 38,48 | 57,67 | 57,67 | 57,67 |
| Pipes | 38,62 | 30,26 | 30,26 | 30,26 |
| Playroom | 34,68 | 40,04 | 40,04 | 35,13 |
| Playtable | 28,47 | 43,34 | 43,34 | 43,34 |
| PlaytableP | 24,83 | 29,88 | 29,88 | 29,88 |
| Recycle | 32,23 | 24,56 | 24,56 | 24,56 |
| Shelves | 33,64 | 45,44 | 45,44 | 45,44 |
| Teddy | 10,61 | 23,21 | 23,21 | 23,21 |
| Vintage | 33,16 | 50,88 | 50,88 | 50,88 |
| AVG | 30,72 | 37,63 | 36,61 | 35,64 |

HCS’nin çalışma çözünürlüğü ve eksik tahmin politikası tam doğrulanamadı. Yazarların AVG satırı %30,72. Yayımlanan 15 sahne yüzdesinin basit ortalaması %30,61. Fark iki ondalık basamağa yuvarlamayla açıklanamayacak kadar büyük; kaynak gerekçe vermiyor. Yerel AVG, sahnelere eşit ağırlık verir. Kaynak tablodaki “Jadelant” yazımı dağıtımdaki tekil “Jadeplant” sahnesine eşlendi. [Shabanian ve Balasubramanian (2021), Tablo 5](https://doi.org/10.2352/ISSN.2470-1173.2021.2.SDA-059)

[hcs_eslesmesi.csv](../results/ortak_test/hcs_eslesmesi.csv) her sahne ve AVG satırı için Fatih’in tüm yöntemlerini, MGSR’yi ve yayın değerini birlikte içerir.

## Benzer yöntemler hangi veri ve ölçüyle sınandı?

Aynı veri kümesinin farklı çekimlerinde, farklı şiddette bozulma veya farklı hata tanımıyla yapılan ölçümler ayrı deneylerdir. Aşağıdaki sonuçlar, benzerlik kurulan yöntem bileşeni ve deney kapsamıyla verilmiştir.

| İlgili proje kolu | Yayın deneyi ve sonuç | Birlikte okurken |
| --- | --- | --- |
| Ham SGBM ve maliyet toplama | Einecke ve Eggert, Middlebury v3 beta training H, Tablo III: MBM %19,8 ve SGM %17,6 Bad-2. | Resmî sunucu tam çözünürlükte puanlar ve sahneleri ağırlıklandırır. Biz H görüntü pikselinde eşikler ve sahnelere eşit ağırlık veririz. |
| Sabit filtreler: ham, bilateral; CLAHE, normalizasyon ve keskinleştirme kontrolleri | Sánchez Trejo ve ark., KITTI 2015 Tablo 3: bilateral 8723,74; filtresiz 8723,78 (yayının MAE ölçeği). | Filtre başına 400 çift bildiriliyor. Kimlikler ve ölçek doğrulanamadı. Bizde 200 etiketli çift ve Bad-3 var. |
| Tekrarlı ve karşıdan aktarım: transfer_1–3, own_detail, donor_detail, donor_opening | Jiao ve ark., KITTI ve Gaussian gürültüsü (σ=25). Şekil 17 alt örneğinde ortak stereo/gürültü giderme Bad-3 %17,86. | Tek örnek. Aynı maske, gerçeklenmiş gürültü ve morfolojik açmayı tek tek sınayan yayın sonucu bulunmadı. |
| Bulanıklık kestirimi ve aktarım: blur_transfer, exposure_blur | Zhu, Tan ve Li, Middlebury 2021. Tablo 3’teki dört satırın eşit ağırlıklı mismatch ortalaması %29,22 → %26,62. | Artroom, Curule, Skiboots, Traproom aileleri ortak. Çekim numarası, eşik, maske ve bozuk görüntü kimliği belirsiz. |
| Kameralar arası pozlama: exposure, exposure_blur | Hirschmüller ve Scharstein, altı fiziksel Middlebury sahnesinde pozlama/ışık çiftleri ile Census ve diğer eşleşme maliyetlerini karşılaştırdı. | Örtülmeyen piksellerde Bad-1 de raporlanıyor. Çalışmamızın aynı pikselleri için ortak Bad-2 değeri yok. |
| Disparite son işlemi: edge_median | Ma ve ark., Tsukuba, Şekil 1. Ağırlıklı medyanın eklendiği örnekte Bad-1 %4,68 → %1,66. | Tsukuba bu koşunun içinde yok. Yayının başlangıç haritası ve delik doldurması farklı. |

Her projede aynı maskede ölçülmüş değerler ortak test tablolarında yer alır. Özellikle kendi ayrıntısı–donör ayrıntısı karşılaştırması ve morfolojik açma için literatür eşlemesi, aynı yöntemin yayımlanmış bir replikasyonu sayılmaz.

[Einecke ve Eggert (2015) · Tablo III, MBM H / SGM H](https://www.honda-ri.de/pubs/pdf/2966.pdf#page=8)

[Sánchez Trejo ve ark. (2026) · Tablo 3, bilateral / filtresiz](https://www.terc.mx/index.php/terc/article/download/505/363/758#page=4)

[Jiao ve ark. (2017) · Şekil 17 alt, proposed](https://jianbojiao.com/pdfs/ijcv.pdf#page=15)

[Zhu, Tan ve Li (2024) · Tablo 3, dört değerin eşit ağırlıklı ortalaması](https://doi.org/10.1038/s41598-024-59980-x)

[Hirschmüller ve Scharstein (2009) · § deneyler ve Şekil 12–13](https://elib.dlr.de/62524/)

[Ma ve ark. (2013) · Şekil 1a, 1c ve §3.1](https://www.cv-foundation.org/openaccess/content_iccv_2013/papers/Ma_Constant_Time_Weighted_2013_ICCV_paper.pdf)

Her çalışmanın veri bölümü, maske, eşik, kaynak tablosu ve birimi [literatur_protokolleri.csv](../results/ortak_test/literatur_protokolleri.csv) içinde kayıtlıdır.

## Sonuçların kapsamı ve önerilen ek yöntem

### Görüntü kılavuzlu ağırlıklı medyan

Son SGBM çıktısında, 3×3 komşuluğun çoğunluğundan ayrılan geçerli piksel yeniden değerlendirildi. Parlaklığı ve konumu benzer komşular medyanda daha çok ağırlık alır. Boş dispariteler korunur. [Ma ve arkadaşlarının ağırlıklı medyan çalışması](https://www.cv-foundation.org/openaccess/content_iccv_2013/html/Ma_Constant_Time_Weighted_2013_ICCV_paper.html) bu küçük kontrol kolunun dayanağıdır.

Temiz çiftlerde ve bulanık bölgelerde ham SGBM’ye göre eşit-küme ortalama farkı sırasıyla -0,0006 ve -0,0074 yüzde puandır. Bu müdahale görüntüyü onarmadan disparite haritasını değiştirir.

### Hangi sonuç ne kadar taşınabilir?

Gerçek görüntülere sayısal bozulma eklemek, konumu ve şiddeti bilinen bir deney sağlar. Sensör titreşimi, hareket bulanıklığı ve uzamsal olarak değişen gerçek optik bulanıklık aynı dağılımdan gelmeyebilir. Girdi çözünürlüğü değiştiğinde sigma, filtre boyutu ve arama genişliği de yeni ölçekte yorumlanmalıdır.

Recep’in DrivingStereo geliştirme kaydında yağmurlu 500 karede Bad-2 %47,63 → %44,09, sisli 500 karede %44,74 → %44,67. StereoWaterdrop’ta R1 kuru mercek tahminiyle uyuşmazlığı ölçer. Bu değer gerçek disparite Bad-2 ile karşılaştırılamaz. Princeton ve gerçek 2021 çoklu pozlama çekimleri için özgün kayıtlara başvuruldu. Bu finalde yeniden işlenen ETH3D, KITTI ve Middlebury deneyleri yukarıda tanımlanan ölçektedir. Recep’in eski Middlebury 2005/06, Spring ve RobustSpring geliştirme serileri burada yeni eşli test sağlamadı.

### Gelecek deney

Önce yerel ve küresel pozlama farkını ayrı pozlanmış yeni fiziksel sahnelerde karşılaştırın. Çeyrek, yarım ve tam ölçekte aynı çiftleri işleyerek arama alanı ile müdahale boyutunu ayrı kontrol edin. Düşük ışık genellemesi için [DSEC’in RGB referanslı dizileri](https://dsec.ifi.uzh.ch/data-format/) sürüş bazında ayrılabilir. Aydınlık ve karanlık sonuçları ayrı verin.

İlgili kaynaklar ve her yöntemin ders konularıyla ilişkisi [LITERATUR.md](../../fatih_deneyleri/LITERATUR.md) dosyasındadır. Filtre ve yöntem ayarları bu çalışmada eğitimle öğrenilmedi.
