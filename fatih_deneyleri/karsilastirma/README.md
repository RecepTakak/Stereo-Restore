# Recep’in yöntemiyle eşlenmiş stereo karşılaştırması

Bu klasörde Fatih’in yöntemleri ile Recep’in Stereo-Restore (MGSR) onarımı aynı stereo çiftlerinde çalıştırılır. Fatih’in yöntemleri doğrudan [kişisel deney paketinden](../fatih_deneyleri/README.md) içe aktarılır. Hazır değerlendirmeyi incelemek için [ortak hata tablosunu](results/ortak_test/recep_ilk5_hata.csv) veya [final raporunu](raporlar/FINAL_RAPOR.md) aç.

## Aynı eşleyiciyle sonuç

| Yöntem | ETH3D · 594 koşul | Middlebury 2021 · 24 standart çekim | Middlebury 2014 Perfect · 3 standart çekim |
|---|---:|---:|---:|
| Fatih · pozlama ve bulanıklık | %47,17 | %38,18 | %35,10 |
| Fatih · pozlama | %47,54 | %38,05 | %35,06 |
| Fatih · bir tur aktarım | %47,51 | %38,64 | %35,83 |
| Fatih · iki tur aktarım | %46,74 | %39,02 | %36,12 |
| Fatih · üç tur aktarım | %46,23 | %39,27 | %36,31 |
| Recep · MGSR | %28,72 | %38,22 | %35,50 |

Bütün değerler Bad-2 yüzdesidir ve aynı gri SGBM ile hesaplandı. ETH3D’de 27 sahnenin her birinde 22 koşul var. Middlebury 2014 sonucu erişilebilen üç standart çekimi kapsar. Ayrı sütunlarda saklanan özgün renkli SGBM karşılaştırması, eşleyici seçiminin etkisini de içerir. [Arşiv kapsamı](results/ortak_test/recep_final_support.csv) · [Renkli eşleyicinin yerel tekrar kontrolü](results/ortak_test/recep_final_renk_kontrol.csv)

## Yeniden çalıştırma

Komutları **depo kökünde**, ana README’deki ortamla çalıştır. Kaydedilmiş sonuçları okumak ve raporu üretmek için ham görüntülere ihtiyaç yoktur. Kaynak arşivi MGSR’yi çalıştırmak ve arşivdeki özgün kayıtları okumak için gerekir.

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m karsilastirma.referans_arsivi
& $py -m karsilastirma.run_recep --suite archive --out runs/recep_arsiv
& $py -m karsilastirma.run_recep --suite local --limit 1 --out runs/recep_bir_cift
& $py -m pip install python-docx
& $py -m karsilastirma.rapor_uret
```

Referans hazırlama komutu, depoya dahil edilen [özgün kaynak arşivini](references/Stereo-Restore-main.zip) doğrular. Böylece aynı MGSR kodu ve arşiv ölçümleri çevrimdışı da kullanılabilir. İnternetsiz kullanım için elindeki ZIP’i `python -m karsilastirma.referans_arsivi --source <dosya>` ile hazırlayabilirsin. 85 kaynak ve sonuç dosyasının adları ile içerikleri doğrulanır. Veri kullanan adımlarda `STEREO_DATA_DIR` veya `--data` ile veri kökünü ver. Princeton ve çoklu pozlama gibi özgün düzenler için `run_recep --data` ilgili arşivin veri kökünü bekler. [Recep’in projesi ve sabit sürüm](https://github.com/RecepTakak/Stereo-Restore/tree/b5e2dc27003729831fde913395b57aa85a61a56a) · [Kaynak ve veri düzeni](references/README.md)

| Betik | Hangi karşılaştırmayı yapıyor? |
|---|---|
| [run_recep.py](run_recep.py) | Yerel ve özgün çekim listelerini işler. Recep’in ham, renkli MGSR ve ortak gri MGSR sonuçlarını üretir. |
| [ortak_test.py](ortak_test.py), [kaynak_kimligi.py](kaynak_kimligi.py) | Beş veri kümesinde 460 standart çiftin girdilerini, etiketlerini ve maskelerini tanımlar ve puanlar. |
| [ortak_kosullar.py](ortak_kosullar.py) | Aynı 25 çift üzerinde beş yapay bozulmada aynı maskeyi kullanır. |
| [recep_final_hata.py](recep_final_hata.py), [recep_m2014.py](recep_m2014.py) | Recep’in özgün ETH3D ve Middlebury koşullarını ve sahne kapsamını denetler. |
| [eski_eslesme_kontrol.py](eski_eslesme_kontrol.py) | İlk 41 çift/koşulun kimlik ve ölçüm kayıtlarını tekrar doğrular. |
| [ortak_middlebury_h.py](ortak_middlebury_h.py), [karsilastirma_tablosu.py](karsilastirma_tablosu.py) | Middlebury’nin dağıtılan H çözünürlüğünde yerel ölçümleri ve yayınlardaki sahne sonuçlarını raporlar. |
| [ortak_raft.py](ortak_raft.py) | Aynı girdilerde hazır RAFT-Stereo ağırlıklarıyla çıkarım yapar veya mevcut çıktıları ortak tabloyla birleştirir. Çıkarım için ayrıca PyTorch, SciPy, opt-einsum, RAFT-Stereo kodu (`--repo`) ve Scene Flow ağırlığı (`--checkpoint`) gerekir. |
| [rapor_uret.py](rapor_uret.py) | Her iki paketin kayıtlı sonuçlarından Markdown ve Word raporu üretir. |

[594 koşulun adım adım yeniden üretimi](results/ortak_test/recep_final_protokol.md) · [Çift düzeyindeki ölçümler](results/ortak_test/recep_final_pairs.csv) · [Yayın karşılaştırmalarının protokolleri](results/ortak_test/literatur_protokolleri.csv)
