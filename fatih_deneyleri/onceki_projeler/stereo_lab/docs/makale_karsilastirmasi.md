# Aynı stereo çiftlerinde SGBM ve yayın sonuçları

Araştırma sorumuz, aynı sahnenin iki görüntüsüne uygulanan işlem değiştiğinde yanlış veya eksik disparite tahminlerinin azalıp azalmadığıdır. Bu deney veri kümesindeki görüntü çiftlerini kullanır. Kod ek bulanıklık veya kontrast bozulması uygulamaz. Ders yöntemleri ve SGBM bu bilgisayarda çalıştırıldı. Öğrenilmiş modellerin değerleri yayınlardan alındı.

| Veri kümesi | Hedef çift | Ölçülen çift | Yöntem sayısı |
|---|---:|---:|---:|
| Middlebury 2014 H | 15 | 15 | 12 |
| Middlebury 2021 | 24 | 24 | 12 |
| ETH3D | 27 | 27 | 12 |
| KITTI 2012 | 194 | 194 | 12 |
| KITTI 2015 | 200 | 200 | 12 |

## Hata yüzdesi nasıl okunur?

Disparite bir noktanın sol ve sağ görüntülerdeki yatay konum farkıdır. Referans 20 piksel, tahmin 23 piksel ise mutlak hata 3 pikseldir. Bu örnek ETH3D'nin 1 piksellik eşiğini aşar. KITTI Bad-3 hesabında tam 3 piksel eşik içinde kalır.

All sütunu örtülme durumuna bakmadan geçerli etiketi olan pikselleri içerir. Önce her çiftin hatalı piksel yüzdesini hesaplıyoruz. Ardından her çifte eşit ağırlık veriyoruz. SGBM eşleşme bulamazsa o pikseli hata sayıyoruz. Kapsama, etiketli piksellerin yüzde kaçına sonlu tahmin verildiğini gösterir. Yazarların kodu yoğun tahminlerle çalışır, eksik SGBM çıktıları için bir ceza tanımlamaz. Bu nedenle yayınla fark hem yanlış eşleşmeleri hem de eksik tahminleri yansıtır. [Değerlendirme kodu](https://github.com/bartn8/stereoanywhere/tree/c4aa114b8e4dbba97c41663efb80df95875eeb95) · [Tablo 2](https://openaccess.thecvf.com/content/CVPR2025/papers/Bartolomei_Stereo_Anywhere_Robust_Zero-Shot_Deep_Stereo_Matching_Even_Where_Either_CVPR_2025_paper.pdf#page=6)

Aşağıdaki farkların birimi yüzde puandır. Negatif fark, yöntemin aynı çiftlerde ham SGBM'den daha az hata verdiğini gösterir.

## Stereo Anywhere neden daha düşük hata veriyor?

Stereo Anywhere, Scene Flow üzerinde önceden eğitilmiş RAFT-Stereo ile başlar. Yazarlar tek görüntüden derinlik ipuçları çıkaran Depth Anything V2 Large modelini ikinci bir bilgi kaynağı olarak ekler. Bu kolun ağırlıkları sabit kalırken stereo ağının eğitilebilir bileşenleri yaklaşık 39 bin sentetik çift içeren Scene Flow üzerinde tek A100 GPU ile üç epok eğitilir. Tablo 2'deki gerçek veri kümeleri bu aşamanın ardından ek eğitim yapılmadan ölçülür. [Makale, §5.1–5.4](https://openaccess.thecvf.com/content/CVPR2025/papers/Bartolomei_Stereo_Anywhere_Robust_Zero-Shot_Deep_Stereo_Matching_Even_Where_Either_CVPR_2025_paper.pdf#page=6)

KITTI 2015'te yayının kendi başlangıç modeli RAFT-Stereo %5,44, son modeli %3,93 Bad-3 verir. Yazarların eklediği bileşenler ve eğitim birlikte 1,51 yüzde puan kazandırır. Projede başlangıç yöntemi OpenCV SGBM'dir. Burada öğrenilmiş ağırlık yoktur. Filtreleme ve güvenilir eşleşme seçiminin etkisini aynı SGBM ayarlarında ölçeriz. İki başlangıç yönteminin farklı olması, makale ile proje arasındaki toplam farkı yalnız ön işleme veya yazılan kod miktarıyla açıklamayı engeller. [Tablo 2](https://openaccess.thecvf.com/content/CVPR2025/papers/Bartolomei_Stereo_Anywhere_Robust_Zero-Shot_Deep_Stereo_Matching_Even_Where_Either_CVPR_2025_paper.pdf#page=6)

## Ön işlemler hangi kümelerde işe yaradı?

Aşağıda ham SGBM'nin hatası ve her değişikliğin bu hataya etkisi yer alıyor. Örneğin −1,45 puan, sahne ortalamasında her 100 etiketli pikselde yaklaşık 1,45 daha az hatalı veya eksik tahmin anlamına gelir.

| Küme | Ham SGBM (%) | Bilateral (puan) | CLAHE (puan) | Karşıdan doku aktarımı (puan) | En düşük hatalı yerel yöntem |
|---|---:|---:|---:|---:|---|
| Middlebury 2014 H | 37,63 | 1,11 | 0,73 | 0,0021 | `adaptive_sgbm` (%35,81) |
| Middlebury 2021 | 40,31 | -2,39 | 9,11 | -0,09 | `bilateral_sgbm` (%37,92) |
| ETH3D | 28,90 | -1,45 | 3,79 | -0,08 | `bilateral_sgbm` (%27,44) |
| KITTI 2012 | 19,91 | 0,41 | 0,93 | -0,08 | `adaptive_sgbm` (%19,10) |
| KITTI 2015 | 21,09 | 0,25 | 1,37 | -0,10 | `adaptive_sgbm` (%20,57) |

Doku aktarımı, diğer kamerada aynı yüzeye karşılık geldiği tahmin edilen yamadan ayrıntı alır. Bu tabloda özgün çiftler kullanıldığı için, bulanık bölgeyi onarma hipotezini ayrıca aynı sahnenin temiz ve kontrollü bozulmuş sürümlerinde incelemek gerekir. [Ders deneyleri](dersten_stereoya.md)

## Middlebury 2014 H · 15 çift

Bu kümede en düşük Bad-2 %35,81 ile `adaptive_sgbm` yönteminde ölçüldü. Ham SGBM %37,63 hata verdi. Aynı All sütununda Stereo Anywhere %6,96, RAFT-Stereo %11,15 hata bildiriyor. [Tablo 2](https://openaccess.thecvf.com/content/CVPR2025/papers/Bartolomei_Stereo_Anywhere_Robust_Zero-Shot_Deep_Stereo_Matching_Even_Where_Either_CVPR_2025_paper.pdf#page=6)

| Yöntem | Bad (%) ↓ | SGBM ile fark (puan) | Kapsama (%) | Daha iyi / eşit / daha kötü çift |
|---|---:|---:|---:|---:|
| `adaptive_sgbm` | 35,81 | -1,82 | 75,33 | 15 / 0 / 0 |
| `sag_ayrinti` | 37,62 | -0,01 | 73,02 | 8 / 0 / 7 |
| `sol_ayrinti` | 37,62 | -0,01 | 73,01 | 8 / 0 / 7 |
| `sag_ayrinti_opening` | 37,62 | -0,01 | 73,02 | 7 / 0 / 8 |
| `sgbm` | 37,63 | 0,00 | 73,02 | 0 / 15 / 0 |
| `transfer_sgbm` | 37,63 | 0,0021 | 73,07 | 4 / 0 / 11 |
| `iterative_sgbm` | 37,69 | 0,07 | 73,06 | 3 / 0 / 12 |
| `unsharp_sgbm` | 37,70 | 0,07 | 72,09 | 8 / 0 / 7 |
| `yerel_normalizasyon` | 37,93 | 0,30 | 70,65 | 7 / 0 / 8 |
| `clahe_sgbm` | 38,36 | 0,73 | 71,30 | 3 / 0 / 12 |
| `bilateral_sgbm` | 38,74 | 1,11 | 72,91 | 3 / 0 / 12 |
| `bm` | 57,20 | 19,57 | 45,52 | 0 / 0 / 15 |

Ham SGBM'nin %37,63 hatasının 26,98 puanı eşleşme bulunamayan, 10,65 puanı ise eşleşme bulunup 2 piksel eşiği aşılan yerlerden geliyor.

## Middlebury 2021 · 24 çift

Bu kümede en düşük Bad-2 %37,92 ile `bilateral_sgbm` yönteminde ölçüldü. Ham SGBM %40,31 hata verdi. Aynı All sütununda Stereo Anywhere %7,97, RAFT-Stereo %12,05 hata bildiriyor. [Tablo 2](https://openaccess.thecvf.com/content/CVPR2025/papers/Bartolomei_Stereo_Anywhere_Robust_Zero-Shot_Deep_Stereo_Matching_Even_Where_Either_CVPR_2025_paper.pdf#page=6)

| Yöntem | Bad (%) ↓ | SGBM ile fark (puan) | Kapsama (%) | Daha iyi / eşit / daha kötü çift |
|---|---:|---:|---:|---:|
| `bilateral_sgbm` | 37,92 | -2,39 | 75,87 | 20 / 0 / 4 |
| `adaptive_sgbm` | 40,03 | -0,28 | 74,67 | 18 / 0 / 6 |
| `transfer_sgbm` | 40,22 | -0,09 | 73,40 | 18 / 0 / 6 |
| `iterative_sgbm` | 40,23 | -0,08 | 73,42 | 16 / 0 / 8 |
| `sag_ayrinti` | 40,31 | -0,0031 | 73,25 | 16 / 0 / 8 |
| `sgbm` | 40,31 | 0,00 | 73,24 | 0 / 24 / 0 |
| `sag_ayrinti_opening` | 40,32 | 0,01 | 73,23 | 12 / 0 / 12 |
| `sol_ayrinti` | 40,33 | 0,02 | 73,23 | 4 / 0 / 20 |
| `unsharp_sgbm` | 44,06 | 3,75 | 69,37 | 1 / 0 / 23 |
| `clahe_sgbm` | 49,42 | 9,11 | 64,32 | 0 / 0 / 24 |
| `yerel_normalizasyon` | 58,54 | 18,23 | 53,46 | 0 / 0 / 24 |
| `bm` | 77,11 | 36,80 | 25,31 | 0 / 0 / 24 |

Ham SGBM'nin %40,31 hatasının 26,76 puanı eşleşme bulunamayan, 13,55 puanı ise eşleşme bulunup 2 piksel eşiği aşılan yerlerden geliyor.

## ETH3D · 27 çift

Bu kümede en düşük Bad-1 %27,44 ile `bilateral_sgbm` yönteminde ölçüldü. Ham SGBM %28,90 hata verdi. Aynı All sütununda Stereo Anywhere %1,66, RAFT-Stereo %2,59 hata bildiriyor. [Tablo 2](https://openaccess.thecvf.com/content/CVPR2025/papers/Bartolomei_Stereo_Anywhere_Robust_Zero-Shot_Deep_Stereo_Matching_Even_Where_Either_CVPR_2025_paper.pdf#page=6)

| Yöntem | Bad (%) ↓ | SGBM ile fark (puan) | Kapsama (%) | Daha iyi / eşit / daha kötü çift |
|---|---:|---:|---:|---:|
| `bilateral_sgbm` | 27,44 | -1,45 | 79,80 | 16 / 0 / 11 |
| `adaptive_sgbm` | 28,53 | -0,37 | 80,18 | 18 / 0 / 9 |
| `transfer_sgbm` | 28,81 | -0,08 | 79,29 | 19 / 0 / 8 |
| `iterative_sgbm` | 28,83 | -0,07 | 79,31 | 15 / 0 / 12 |
| `sag_ayrinti_opening` | 28,89 | -0,0044 | 79,20 | 11 / 5 / 11 |
| `sag_ayrinti` | 28,90 | -0,0010 | 79,19 | 10 / 1 / 16 |
| `sgbm` | 28,90 | 0,00 | 79,18 | 0 / 27 / 0 |
| `sol_ayrinti` | 28,91 | 0,01 | 79,18 | 9 / 0 / 18 |
| `unsharp_sgbm` | 30,74 | 1,85 | 78,45 | 8 / 0 / 19 |
| `clahe_sgbm` | 32,68 | 3,79 | 77,16 | 6 / 0 / 21 |
| `yerel_normalizasyon` | 35,27 | 6,38 | 73,00 | 3 / 0 / 24 |
| `bm` | 53,15 | 24,26 | 48,07 | 0 / 0 / 27 |

Ham SGBM'nin %28,90 hatasının 20,82 puanı eşleşme bulunamayan, 8,08 puanı ise eşleşme bulunup 1 piksel eşiği aşılan yerlerden geliyor.

## KITTI 2012 · 194 çift

Bu kümede en düşük Bad-3 %19,10 ile `adaptive_sgbm` yönteminde ölçüldü. Ham SGBM %19,91 hata verdi. Aynı All sütununda Stereo Anywhere %3,90, RAFT-Stereo %4,80 hata bildiriyor. [Tablo 2](https://openaccess.thecvf.com/content/CVPR2025/papers/Bartolomei_Stereo_Anywhere_Robust_Zero-Shot_Deep_Stereo_Matching_Even_Where_Either_CVPR_2025_paper.pdf#page=6)

| Yöntem | Bad (%) ↓ | SGBM ile fark (puan) | Kapsama (%) | Daha iyi / eşit / daha kötü çift |
|---|---:|---:|---:|---:|
| `adaptive_sgbm` | 19,10 | -0,81 | 83,91 | 194 / 0 / 0 |
| `iterative_sgbm` | 19,81 | -0,11 | 83,16 | 154 / 1 / 39 |
| `transfer_sgbm` | 19,83 | -0,08 | 83,12 | 162 / 1 / 31 |
| `sag_ayrinti` | 19,90 | -0,01 | 83,03 | 134 / 0 / 60 |
| `sag_ayrinti_opening` | 19,91 | -0,01 | 83,02 | 124 / 7 / 63 |
| `sgbm` | 19,91 | 0,00 | 83,01 | 0 / 194 / 0 |
| `sol_ayrinti` | 19,92 | 0,01 | 83,00 | 75 / 2 / 117 |
| `bilateral_sgbm` | 20,32 | 0,41 | 82,96 | 57 / 1 / 136 |
| `unsharp_sgbm` | 20,51 | 0,60 | 82,35 | 19 / 0 / 175 |
| `clahe_sgbm` | 20,84 | 0,93 | 82,04 | 48 / 0 / 146 |
| `yerel_normalizasyon` | 23,27 | 3,36 | 79,34 | 13 / 0 / 181 |
| `bm` | 69,94 | 50,02 | 30,64 | 0 / 0 / 194 |

Ham SGBM'nin %19,91 hatasının 16,99 puanı eşleşme bulunamayan, 2,93 puanı ise eşleşme bulunup 3 piksel eşiği aşılan yerlerden geliyor.

## KITTI 2015 · 200 çift

Bu kümede en düşük Bad-3 %20,57 ile `adaptive_sgbm` yönteminde ölçüldü. Ham SGBM %21,09 hata verdi. Aynı All sütununda Stereo Anywhere %3,93, RAFT-Stereo %5,44 hata bildiriyor. [Tablo 2](https://openaccess.thecvf.com/content/CVPR2025/papers/Bartolomei_Stereo_Anywhere_Robust_Zero-Shot_Deep_Stereo_Matching_Even_Where_Either_CVPR_2025_paper.pdf#page=6)

| Yöntem | Bad (%) ↓ | SGBM ile fark (puan) | Kapsama (%) | Daha iyi / eşit / daha kötü çift |
|---|---:|---:|---:|---:|
| `adaptive_sgbm` | 20,57 | -0,53 | 83,05 | 200 / 0 / 0 |
| `iterative_sgbm` | 20,99 | -0,10 | 82,58 | 153 / 0 / 47 |
| `transfer_sgbm` | 20,99 | -0,10 | 82,56 | 169 / 0 / 31 |
| `sag_ayrinti` | 21,09 | -0,01 | 82,45 | 118 / 4 / 78 |
| `sag_ayrinti_opening` | 21,09 | -0,0026 | 82,44 | 103 / 8 / 89 |
| `sgbm` | 21,09 | 0,00 | 82,44 | 0 / 200 / 0 |
| `sol_ayrinti` | 21,10 | 0,0040 | 82,43 | 70 / 10 / 120 |
| `bilateral_sgbm` | 21,34 | 0,25 | 82,47 | 61 / 1 / 138 |
| `unsharp_sgbm` | 21,79 | 0,70 | 81,68 | 14 / 0 / 186 |
| `clahe_sgbm` | 22,47 | 1,37 | 81,08 | 15 / 0 / 185 |
| `yerel_normalizasyon` | 24,81 | 3,72 | 78,42 | 6 / 0 / 194 |
| `bm` | 71,63 | 50,53 | 29,10 | 0 / 0 / 200 |

Ham SGBM'nin %21,09 hatasının 17,56 puanı eşleşme bulunamayan, 3,53 puanı ise eşleşme bulunup 3 piksel eşiği aşılan yerlerden geliyor.

## FoundationStereo ve Fast-FoundationStereo ile karşılaştırma

| Yayın ve model | Middlebury H BP-2 (%) | ETH3D BP-1 (%) | KITTI 2012 D1 (%) | KITTI 2015 D1 (%) |
|---|---:|---:|---:|---:|
| FoundationStereo, karma eğitim | 1,10 | 0,50 | 2,30 | 2,80 |
| Fast-FoundationStereo, sözde etiketli eğitim | 2,20 | 1,22 | 2,35 | 3,25 |

Middlebury için Wen ve arkadaşları yarı çözünürlük ve örtülmeyen bölgeleri kullanıyor. KITTI'de D1, mutlak hatanın hem 3 pikseli hem referansın %5'ini aşmasını gerektirir. Örneğin referans 100 pikselken 4 piksellik hata Bad-3'e girer ve D1 eşiğinin altında kalır. [FoundationStereo, §4.2 ve Tablo 2](https://openaccess.thecvf.com/content/CVPR2025/papers/Wen_FoundationStereo_Zero-Shot_Stereo_Matching_CVPR_2025_paper.pdf#page=6) · [Fast-FoundationStereo, Tablo 4](https://openaccess.thecvf.com/content/CVPR2026/papers/Wen_Fast-FoundationStereo_Real-Time_Zero-Shot_Stereo_Matching_CVPR_2026_paper.pdf#page=8)

### Middlebury H'de iki kamerada görülen alanlar

Yarı çözünürlüklü 15 çiftte, sol resmî maskede değeri 255 olan ve geçerli referans disparitesi bulunan pikseller seçildi. Mutlak hata tam 2 piksel olduğunda piksel doğru sayılır. Tahmini eksik piksel hata sayılır. Bu alanda yayın değerleri FoundationStereo için %1,10 ve Fast-FoundationStereo için %2,20'dir. Yerel değerleri iki ağırlıklandırmayla veriyoruz. Öğrenilmiş modellerin ayrıntılı piksel reddi ve çift ağırlıklandırması yayın tablolarından doğrulanamıyor.

| Yerel yöntem | Örtülmeyen alanda BP-2 makro (%) | BP-2 havuzlanmış (%) | Makro kapsama (%) |
|---|---:|---:|---:|
| `adaptive_sgbm` | 27,24 | 27,71 | 82,59 |
| `sag_ayrinti` | 29,30 | 29,74 | 80,11 |
| `sol_ayrinti` | 29,30 | 29,75 | 80,09 |
| `sag_ayrinti_opening` | 29,31 | 29,75 | 80,10 |
| `sgbm` | 29,31 | 29,75 | 80,10 |
| `transfer_sgbm` | 29,32 | 29,76 | 80,15 |
| `iterative_sgbm` | 29,40 | 29,83 | 80,12 |
| `unsharp_sgbm` | 29,36 | 29,84 | 79,28 |
| `yerel_normalizasyon` | 29,63 | 30,06 | 77,75 |
| `clahe_sgbm` | 30,07 | 30,79 | 78,38 |
| `bilateral_sgbm` | 30,60 | 30,96 | 79,74 |
| `bm` | 51,19 | 52,24 | 50,95 |

Yerel D1 için maske tüm etiketli pikselleri içerir ve eksik tahminler hata sayılır. Makro ortalamada her çift, havuzlanmış değerde her etiketli piksel eşit ağırlık alır. Yayın tabloları çiftler arası ağırlıklandırmayı ve eksik tahmin politikasını tam belirtmediği için rakamlar bu koşullarla yorumlanmalıdır.

| Veri kümesi | Yöntem | Yerel D1 makro (%) | Yerel D1 havuzlanmış (%) |
|---|---|---:|---:|
| KITTI 2012 | `adaptive_sgbm` | 18,96 | 18,63 |
| KITTI 2012 | `iterative_sgbm` | 19,68 | 19,32 |
| KITTI 2012 | `transfer_sgbm` | 19,70 | 19,34 |
| KITTI 2012 | `sag_ayrinti` | 19,77 | 19,41 |
| KITTI 2012 | `sag_ayrinti_opening` | 19,78 | 19,41 |
| KITTI 2012 | `sgbm` | 19,79 | 19,42 |
| KITTI 2012 | `sol_ayrinti` | 19,79 | 19,43 |
| KITTI 2012 | `bilateral_sgbm` | 20,18 | 19,81 |
| KITTI 2012 | `unsharp_sgbm` | 20,39 | 20,01 |
| KITTI 2012 | `clahe_sgbm` | 20,72 | 20,32 |
| KITTI 2012 | `yerel_normalizasyon` | 23,17 | 22,66 |
| KITTI 2012 | `bm` | 69,93 | 69,71 |
| KITTI 2015 | `adaptive_sgbm` | 20,48 | 20,65 |
| KITTI 2015 | `iterative_sgbm` | 20,91 | 21,08 |
| KITTI 2015 | `transfer_sgbm` | 20,91 | 21,09 |
| KITTI 2015 | `sag_ayrinti` | 21,00 | 21,17 |
| KITTI 2015 | `sag_ayrinti_opening` | 21,01 | 21,18 |
| KITTI 2015 | `sgbm` | 21,01 | 21,18 |
| KITTI 2015 | `sol_ayrinti` | 21,01 | 21,18 |
| KITTI 2015 | `bilateral_sgbm` | 21,25 | 21,41 |
| KITTI 2015 | `unsharp_sgbm` | 21,71 | 21,88 |
| KITTI 2015 | `clahe_sgbm` | 22,38 | 22,55 |
| KITTI 2015 | `yerel_normalizasyon` | 24,73 | 24,90 |
| KITTI 2015 | `bm` | 71,60 | 71,66 |

## Deneyin sınırları

Bu çalışma açık referans etiketi bulunan değerlendirme çiftlerini kullanır. Gizli test sunucularına başvuru yapılmadı. Önceki proje deneylerinde ETH3D sahneleri ve üç KITTI 2015 çifti kullanıldı. Ayrıca Middlebury 2014 H içindeki Adirondack, Playtable ve Recycle sahnelerinin başka sürümleri önceki deneylerde yer aldı. Aynı fiziksel sahnenin farklı çekimleri veya çözünürlükleri bağımsız bir genelleme testi sayılmaz. KITTI 2015 özetindeki `previously_unused` satırları önceki üç çifti çıkarır. Yukarıdaki ana karşılaştırmalarda yayının tam bölümü esas alınır.

SGBM ve diğer yerel yöntemlerde ağırlık eğitimi yapılmadı. Bir yöntemin daha düşük ortalama vermesi, her sahnede daha iyi sonuç vereceği anlamına gelmez. Bu yüzden eşleşmiş sahne sayıları da raporlandı. Seçilen yöntemi yeni kamerada doğrulamak için ayar seçiminde kullanılmayan sahneler gerekir.
