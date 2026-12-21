# SGBM'den öğrenilmiş stereo modellerine

## Hangi soruyu test edeceğiz?

Bu proje için ilk hedef, aynı sahnede SGBM'nin bulanık ya da düşük kontrastlı bölgelerde yaptığı hatayı azaltmak. İkinci hedef ise aynı bozuk çiftlerde hazır bir sinir ağının ne kadar kazanç sağladığını ölçmek. Aşağıdaki GPU deneyleri geliştirme planıdır. Projenin ölçülmüş CPU sonuçları ayrı raporda yer alır.

| Aday | Projede rolü | İlk ölçüm |
|---|---|---|
| OpenCV SGBM | Eğitilecek ağırlığı olmayan temel yöntem | Ham görüntülerde hata, kapsama, CPU süresi |
| FoundationStereo (Wen ve ark., CVPR 2025) | Güçlü çevrimdışı referans | Dondurulmuş ağırlıkla ham ve bozuk çiftler arasındaki hata farkı |
| Fast-FoundationStereo (Wen ve ark., CVPR 2026) | Doğruluk ve çalışma süresini birlikte incelemek | Aynı çözünürlükte 4 ve 8 güncellemenin farkı |

### Windows 11'de ilk GPU tahmini

VS Code'da WSL2 terminalini aç. Aşağıdaki kabuk komutları Linux ve NVIDIA GPU içindir. İlk kontrolde `nvidia-smi` GPU'yu göstermeli. CPU deneyinin Python ortamını kullanmaya devam edebilirsin. İki araştırma deposunun ortamları kendilerine özgüdür. Depoları ayrı dizinlerde tut. Sürümü yeniden üretmek için her depo içinde `git rev-parse HEAD` çıktısını deney kaydına ekle.

**FoundationStereo.** Resmî depodaki *Model Weights* bölümünden ViT-Large araştırma paketini indir. Klasörün tamamını `pretrained_models/23-51-11/` altına koy. İkinci seçenek, ViT-Small tabanlı `11-33-40` paketidir. Yapılandırma dosyaları ve seçilen ağırlık aynı paketten gelmeli. [Kurulum ve ağırlıklar](https://github.com/NVlabs/FoundationStereo#model-weights)

```bash
git clone https://github.com/NVlabs/FoundationStereo.git
cd FoundationStereo
conda env create -f environment.yml
conda run -n foundation_stereo pip install flash-attn
conda activate foundation_stereo

# Sol referanslı dispariteyi hesapla. Nokta bulutunu ilk koşuda kapalı tut.
python scripts/run_demo.py \
  --left_file assets/left.png --right_file assets/right.png \
  --ckpt_dir pretrained_models/23-51-11/model_best_bp2.pth \
  --out_dir outputs/demo --scale 1 --get_pc 0 --remove_invisible 0
```

**Fast-FoundationStereo.** Ayrı terminalde resmî depoyu aç ve *Research checkpoints* bağlantısından `23-36-37` klasörünü `weights/` altına yerleştir. Aşağıdaki sürümler yazarların araştırma ortamındaki örnektir. WSL'de PyTorch'un CUDA'ya erişimini kontrol ettikten sonra örneği çalıştır. [Kurulum ve ağırlıklar](https://github.com/NVlabs/Fast-FoundationStereo#environment-setup)

```bash
git clone https://github.com/NVlabs/Fast-FoundationStereo.git
cd Fast-FoundationStereo
conda create -n ffs python=3.12 -y
conda activate ffs
python -m pip install torch==2.6.0 torchvision==0.21.0 xformers --index-url https://download.pytorch.org/whl/cu124
python -m pip install -r requirements.txt
python -c "import torch; print(torch.cuda.is_available())"

# Aynı çifti daha sonra valid_iters=4 ile ikinci bir çıktı dizinine yaz.
python scripts/run_demo.py \
  --left_file demo_data/left.png --right_file demo_data/right.png \
  --model_dir weights/23-36-37/model_best_bp2_serialize.pth \
  --intrinsic_file demo_data/K.txt --out_dir outputs/iter8 \
  --scale 1 --get_pc 0 --valid_iters 8 --max_disp 192 --remove_invisible 0
```

Bunlar depoların demo verisinde kurulum kontrolüdür. Deneyde iki dosya yolunu her koşuldaki **aynı bozulmuş sol ve sağ PNG** ile değiştir. PNG'leri SGBM'ye verdiğin çözünürlükte kaydet ve model tarafında ölçeği 1 tut. Böylece bir piksellik hata her iki yöntem için aynı yatay uzaklığı ifade eder. GPU belleği yetmediğinde her iki yöntemi de daha küçük bir ortak çözünürlükte yeniden ölç. GT disparitesini görüntünün yatay küçültme oranıyla çarp.

### Skor hesabında kullanılacak çıktı

İki resmî Python demosu da renkli bir önizleme üretir. Önizleme renkleri metrik hesaplamaya uygun sayısal değerleri korumaz. Demoların yerel kopyasında dolgu kaldırıldıktan ve `disp` iki boyutlu NumPy dizisine dönüştükten hemen sonra aşağıdaki satırı ekle. Böylece tahminler bozulma koşuluna özel çıktı klasöründe piksel birimiyle saklanır. Fast sürümünün demo penceresi tuşa basılmasını bekler. Toplu veya grafik ekransız kullanım için yerel kopyada `imshow` ve `waitKey` çağrılarını atla. [Foundation demo kaynak kodu](https://github.com/NVlabs/FoundationStereo/blob/master/scripts/run_demo.py) · [Fast demo kaynak kodu](https://github.com/NVlabs/Fast-FoundationStereo/blob/master/scripts/run_demo.py)

```python
# disp, sol referans görüntüsünün boyutunda tam hassasiyetli disparite haritasıdır.
np.save(f"{args.out_dir}/disp_px.npy", disp.astype(np.float32))
```

Bu diziye SGBM'nin sabit nokta dönüştürme katsayısı 1/16 uygulanmaz. Hata hesabında veri kümesinin geçerli GT maskesini kullan. GPU zamanı için modeli bir kez yükle, birkaç ısınma geçişi yap, süre ölçümünün hemen öncesi ve sonrasında CUDA'yı senkronize et. Diskten okuma, model yükleme ve görüntü kaydetme sürelerini ayrıca tut.

## SGBM üzerinde sistematik ayar seçimi

1. Çalışma çözünürlüğünü ve her veri kümesindeki arama aralığını geliştirme başlamadan sabitle. Kalibrasyon veya kullanım alanındaki yakınlık sınırı aralığı belirleyebilir. Sol-sağ yönünü tutarlı kullan. Yanlış aralık içindeki bir görüntüyü keskinleştirmek, dışarıda kalan gerçek kaymayı buldurmaz.
2. İlk taramada blok boyutunu 3, 5 ve 7; `uniquenessRatio` değerini 5, 10 ve 15 al. Her denemede tek kanallı giriş için P1 = 8 × blok², P2 = 32 × blok² ile başla. Büyük blok düz yüzeyde daha çok destek toplar. İnce cisim kenarında iki derinliği aynı bloğa katabilir. Bozuk bölge ile nesne sınırındaki hatayı ayrı izle.
3. En iyi iki yapılandırmanın her birinde P2/P1 oranını 2, 4 ve 8 olarak dene; P2 her zaman P1'den büyük olmalı. Diğer parametreleri sabitle. Bu ikinci aşama, yöntem sayısını büyütmeden keskinlik ile süreklilik arasındaki değişimi ölçer.
4. Filtre etkisini ayrı ölç. Önce ham SGBM, sonra tek ön işlem ve aynı SGBM, en son güven kontrollü iki görüntüden onarım ve aynı SGBM. Düşük kontrastta CLAHE yanlış dokuları da güçlendirebilir. Gürültüde bilateral filtre, pencere büyüdükçe ince kenarları bastırabilir. Kazanç yalnızca bozuk dikdörtgen içinde görülüyorsa görüntünün tamamına ait skoru ayrıca bildir.

## Etiketli veriyle uyarlama

**Veriyi önce fiziksel sahneye göre ayır.** Aynı çiftten üretilen temiz görüntü, bütün bozulmalar ve bütün kesitler tek bölümde kalmalı. ETH3D'de aynı mekânın farklı çiftlerini ve KITTI'de kaynağı bilinen aynı sürüşü bir grup olarak ele al. Kimliği belirsiz sürüş örnekleri için bağımsız sürüş iddiası kurma. Veri az olduğunda gruplu çapraz doğrulama kullan. Harici veri kümesine genellemeyi ölçmek için bir veri kümesini bütünüyle testte tut. Önceden sonuçlarını incelediğin 33 çifti geliştirme havuzu olarak işaretle; nihai iddia için ayrıca hiç incelenmemiş sahne seç.

**Önce dondurulmuş model.** Ağırlıkları değiştirmeden temiz ve bozuk çiftler üzerindeki sonuçları kaydet. Dondurulmuş bir ağın dahi temiz görüntüdeki hatası yüksekse önce kalibrasyon, görüntü sırası, RGB/BGR sırası, giriş ölçeği ve GT hizasını kontrol et. Yapılandırma dosyası ve ağırlığın SHA-256 özeti de kayıtta bulunsun.

**Sonra küçük bir düzeltme ağı.** SGBM'nin ürettiği haritaya sınırlı bir düzeltme ekleyen küçük bir ağ, az veri ve kısıtlı GPU için ilk öğrenilebilir seçenektir. Girdi olarak sol görüntü, SGBM disparitesi, geçerlilik maskesi, sol-sağ geri dönüş hatası ve eşleşen iki yamanın parlaklık farkını kullan. Geçersiz dispariteyi geçici olarak sıfırla ve ayrı bir kanalda eksik olduğunu belirt. Ağı yalnız geçerli SGBM noktalarını düzeltmek üzere eğitirsen kapsama aynı kalır. Boşluk doldurmayı bağımsız bir sonraki deney olarak ölç.

**Kayıp ve artırma.** Geçerli referans disparitesinde Smooth L1 kaybını ortala. Bu kayıp küçük hatalarda karesel, büyük hatalarda doğrusal davranır. Temiz ve bozuk sürüm aynı geometriden geldiğinde hedef disparite aynıdır. Bir minibatch içinde iki sürüme de yer ver, yalnızca tek kamerada ve iki kamerada bozulma örnekleri üret. Yatay yeniden boyutlandırmada dispariteyi yatay ölçekle çarp; aynı konumdan kırpılan dikdörtgenlerde kayma değeri korunur. Bağımsız sol ve sağ geometrik kırpmalar GT'yi değiştirir. KITTI sıfır kodlarını kayıptan çıkar.

```python
# Örnek eğitim adımı. pred ve gt aynı ölçekte ve aynı boyutta [B,H,W] olmalı.
valid = torch.isfinite(gt) & (gt >= 0) & label_mask
if valid.any():
    loss = torch.nn.functional.smooth_l1_loss(pred[valid], gt[valid], beta=1.0)
    optimizer.zero_grad(set_to_none=True)
    loss.backward()
    optimizer.step()
```

**Büyük modelde ince ayar.** Eğitim destekleyen bir model uygulaması ve ara tensörlere erişim gerekir. Yukarıdaki iki demo çıkarım giriş noktalarıdır. İlk uyarlamada özellik çıkarıcıyı dondur, yalnız disparite güncelleme/çıkış katmanını eğit. Erken durdurmayı bağımsız doğrulama sahnelerinde izle. Etiketli sahne çeşitliliği yeterliyse son özellik bloğunu küçük öğrenme oranıyla açmayı ayrı bir deney olarak ekle. Sözde etiket kullanacaksan yalnız eğitim bölümünde üret; gerçek GT ve dondurulmuş öğretmenin tahminini ayrı alanlarda tut. Öğretmenin hatalarını taşıyabilen bölgelerde geometrik güven filtresi kullan.

## Başarı kararını hangi protokolle vereceğiz?

Her aday için aynı girdi dosyalarıyla eşlenmiş sahne farkını hesapla. Öncelikli ölçütü önceden seç. Örneğin hedef bozulma bölgesindeki Bad-2'yi azaltırken temiz sahnedeki Bad-2 artışını en fazla 0,5 yüzde puanla sınırlandırmak, burs/proje değerlendirmesinde savunulabilir bir **proje hedefidir**. Süre sınırını uygulamanın cihaz gereksinimi belirler. İyileşen sahne sayısını, medyan farkı ve örnek sayısını yaz. Yeterli bağımsız sahne olduğunda belirsizliği piksel yerine sahne grubundan yeniden örnekleyerek ver. Üç örnekli bir veri kümesinde tek tek farkları da göster.

Makaleyi aşma iddiası için aynı test bölümü, GT maskesi, çözünürlük, hata eşiği ve yayımlanan checkpoint'in eğitim erişimi gerekir. Bu projenin kontrollü bulanıklık/kontrast testinde dondurulmuş hazır modeli geçmek ise ayrı, ölçülebilir bir sonuçtur. Geliştirme testleri için bir satır, kilitlenmiş dış test için ikinci satır tut. Eğitim verisi ve resmî skorlar için paket içindeki literatür incelemesine başvur.
