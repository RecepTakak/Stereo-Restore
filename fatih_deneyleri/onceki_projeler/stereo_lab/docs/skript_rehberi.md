# Stereo projesinde hangi Python dosyasını çalıştırmalıyım?

Komutları `stereo_lab` klasöründe, PowerShell terminalinden çalıştırın. Bu bilgisayardaki hazır Python ortamını aşağıdaki satırla seçebilirsiniz.

```powershell
$py = '..\stereo_middlebury\.venv\Scripts\python.exe'
```

Bu bilgisayarda deney görüntüleri `datasets/` altında saklanır. Başka bir bilgisayarda bir veri kümesini hazırlamak için örneğin `& $py paper_data.py download --dataset kitti2015` komutunu çalıştırın. Middlebury indirmesi için `--source mirror` seçeneği de vardır. `& $py paper_data.py check --dataset kitti2015` veri kümesindeki sahne listesini kontrol eder. Dosya düzeyinde kaynak ve özet bilgileri [kaynak manifestosunda](kaynak_manifestosu.csv) bulunur.

## Deney çalıştıran dosyalar

| Yapmak istediğiniz iş | Betik | Girdi | Elde edeceğiniz çıktı |
|---|---|---|---|
| RAFT önünde küçük bir filtre ağı eğitip SGBM ve sabit filtrelerle karşılaştırmak | `raft_ders_deneyi.py` | Scene Flow başlangıç ağırlığı, KITTI 2012/2015 arşivleri | Doğrulama eğrisi, seçilmiş küçük ağ, koşul ve bölge bazında test CSV'leri. [Kurulum ve kullanım](raft_ders_deneyi.md) |
| Yayınlarla karşılaştırma raporunu güncellemek | `paper_compare.py` | `results/paper` altındaki tamamlanmış sahne ve özet CSV'leri | `docs/makale_karsilastirmasi.md` ve yöntemleri yan yana getiren `results/paper/comparison.csv` |
| Makaledeki sonucun ölçüldüğü çiftlerde kendi yöntemimizi sınamak | `paper_benchmark.py` | İlgili veri kümesinin doğrultulmuş sol ve sağ görüntüleri, sol referans disparitesi | Makale karşılaştırması için yöntem ve sahne bazında hata ölçümleri |
| Bulanıklık, gürültü ve kontrast kaybının etkisini ayrı ayrı ölçmek | `benchmark.py` | `datasets/` altındaki etiketli sahneler, yöntemler ve bozulma türleri | `results/benchmark.csv`. Aynı görüntünün tamamı ve sol dikdörtgeni için ayrı satırlar |
| Derste gördüğünüz işlemlerin katkısını incelemek | `ders_deneyi.py` | Etiketli çiftler, istenirse tek sahne | `results/ders_deneyi.csv`. Baz SGBM, yerel normalizasyon, sol veya sağ ayrıntı ve morfolojik açma karşılaştırması |
| Blok boyutunu seçmek | `tune_sgbm.py` | `datasets/data` içindeki Middlebury ve `datasets/kitti` içindeki KITTI sahneleri | `results/tuning.csv`. 3, 5 ve 7 piksellik pencereler arasında Middlebury'de seçilen ayar ve KITTI ölçümü |
| Farklı bir fiziksel ortamda hangi yöntemin işe yaradığını sınamak | `select_method.py` | `benchmark.py` çıktısı | Seçtiğiniz CSV dosyası. Her satırda dışarıda bırakılan ortam, diğer ortamlarda seçilen yöntem ve bu ortamdaki SGBM farkı |
| Tek stereo çiftinin haritasını görmek | `compare_pair.py` | Doğrultulmuş, aynı boyutta iki görüntü ve arama genişliği | Varsayılan `pair_results/` içinde yöntem başına renkli PNG ve piksel biriminde sayısal NPY |
| Bir dış modelin kendi deneyimizdeki hatasını ölçmek | `external_model.py` | Önce sahne ve bozulma ayarı, sonra dış modelden gelen sol referanslı kayan noktalı NPY | İlk çalıştırmada deney çiftinin iki PNG dosyası, ikinci çalıştırmada aynı sahne için metrik CSV'si. Varsayılan kök `external/` |

## Betiklerin çağırdığı modüller

| Dosya | Kodda nereden başlamalı? | İşlev |
|---|---|---|
| `paper_data.py` | `list_scenes(root, dataset)` ve `load_pair(root, dataset, scene)` | Makale deneyindeki bölümleri tarar, beklenen çift sayısını doğrular. Sol ve sağ görüntüyü ve sol referans disparitesini veri kümesinin kullandığı dosya biçiminden okur. |
| `methods.py` | `predict(left, right, count, method)` | İki görüntüyü ve arama genişliğini alır, sol görüntüdeki her piksel için yatay kaymayı hesaplar. Baz SGBM, BM ve altı SGBM değişkesi burada bulunur. Geçersiz tahminlerin değeri `NaN` olur. |
| `matching.py` | `matchers(count)` | İki yönde çalışacak SGBM eşleştiricilerini aynı pencere ve düzgünlük cezalarıyla kurar. Modüldeki `repair` ayrıca dışarıdan hasar maskesi alan bir deney işlevidir. Sekiz ana yöntemin otomatik onarım kodu `methods.py` içindedir. |
| `data_io.py` | `load_scene(folder, factor)` | PNG çiftiyle referans PFM'yi aynı koordinat sistemine taşır. Genişlik yarıya inerse piksel birimindeki dispariteyi de yarıya indirir. `cloud` kamera kalibrasyonundan üç boyutlu nokta bulutu yazar. |

## Bir sonucu adım adım izlemek

Örneğin KITTI sahnesinde sol tarafın bulanıklaşmasını araştırıyorsanız önce ders deneyini tek sahnede çalıştırın. CSV'de `case=blur` ve `region=left_roi` satırlarını seçin. `sgbm` ve `sag_ayrinti` satırlarının `bad2_pct` değerleri arasındaki fark, sağ kameradan ayrıntı aktarımının o sahnenin o bölgesindeki etkisini yüzde puan olarak verir. `coverage_pct` aynı bölgede kaç etiketli piksel için tahmin elde edildiğini gösterir.

```powershell
& $py ders_deneyi.py --data datasets --dataset KITTI2015 --scene 000000 --out results/ders_000000.csv
```

Eşleşmenin görüntüde nerede değiştiğini görmek için aynı sahnenin klasördeki hazır bulanık çiftini kullanabilirsiniz. İki yöntemin PNG'leri aynı renk ölçeğindedir. Sayısal bir piksel karşılaştırması için NPY'leri okuyun.

```powershell
$sahne = 'examples/KITTI2015/000000/blur_left_42'
& $py compare_pair.py "$sahne/left.png" "$sahne/right.png" --range-px 96 --methods sgbm transfer_sgbm --out results/haritalar_000000
```

Makale deneyinin veri kümesi seçeneklerini görmek için yardım komutunu kullanabilirsiniz. `benchmark.csv` içindeki kontrollü bozulma sonuçlarında eşik, küçültülmüş görüntünün piksel birimindedir. Makale karşılaştırmasında veri kümesinin çözünürlüğünü, eşik değerini ve geçerli referans maskesini birlikte okuyun.

```powershell
& $py paper_benchmark.py --help
& $py paper_benchmark.py --dataset eth3d --methods sgbm adaptive_sgbm --out results/eth3d_iki_yontem
```

İkinci komut ETH3D'deki etiketli çiftlerin her birini iki yöntemle işler. `eth3d_pairs.csv` tek tek sahnelerin ölçümlerini, `eth3d_summary.csv` her yöntemin küme genelindeki sonuçlarını içerir. Örneğin `coverage_macro_pct` değeri, her sahneye eşit ağırlık verilerek hesaplanan tahmin kapsamasıdır. Varsayılan yöntem listesi sekiz ana yöntemi ve dersten uyarlanan dört yöntemi kapsar.

`datasets/` deney girdilerini, `examples/` açıp inceleyebileceğiniz bir örnek çifti, `results/` çalıştırma çıktılarını, `docs/` ise makale ve ders açıklamalarını içerir. Yeni bir denemeyi mevcut bozulma deneyinden ayrı saklamak için ilgili betiğin `--out` seçeneğine farklı bir ad verin.
