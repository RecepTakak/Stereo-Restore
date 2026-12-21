"""Doğrultulmuş 8 bit stereo çiftlerden sol referanslı disparite kestirimi.

predict(left, right, count, method) çalışma çözünürlüğünde piksel birimiyle
float32 harita döndürür. NaN, eşleştiricinin tahmin üretemediği noktadır.
Çiftler aynı boyutta ve aynı anda çekilmiş kabul edilir. Modüllere gerçek
disparite, bozulma maskesi, bozulma türü veya temiz orijinal verilmez.
"""
import cv2
import numpy as np

from matching import matchers


METHODS = ("sgbm", "bm", "clahe_sgbm", "bilateral_sgbm", "unsharp_sgbm",
           "adaptive_sgbm", "transfer_sgbm", "iterative_sgbm")


def _gray(image):
    if image.ndim == 2:
        return image
    if image.ndim == 3 and image.shape[2] == 3:
        return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    raise ValueError("Tek kanallı gri ya da üç kanallı BGR görüntü bekleniyor.")


def _disparity(matcher, ref, other):
    # OpenCV 1/16 piksel çözünürlükte tamsayı üretir. Sağ referanslı
    # eşleştirmede negatif kayma geçerlidir. Geçersiz kodu belirlemek
    # için her yönün kendi minDisparity parametresini kullanırız.
    d = matcher.compute(ref, other).astype(np.float32) / 16
    d[d < matcher.getMinDisparity()] = np.nan
    return d


def _prefilter(image, method):
    if method == "clahe_sgbm":
        # Izgaradaki her bölgenin histogramını sınırlayarak yerel kontrastı aç.
        # Ayrı görüntülerin histogramları farklıysa görünüş farkı da yaratabilir.
        return cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(image)
    if method == "bilateral_sgbm":
        # Uzamsal olarak yakın ve parlaklığı benzer pikselleri birleştir.
        # Gürültü bastırılırken düşük kontrastlı ince kenarlar kaybolabilir.
        return cv2.bilateralFilter(image, d=5, sigmaColor=25, sigmaSpace=3)
    # Yüksek frekans bileşeninin %70'ini geri ekle. 8 bit aralıkta doyum
    # uygulanır. Bu işlem gürültüyü de büyütebilir.
    blurred = cv2.GaussianBlur(image, (0, 0), 1.1)
    return cv2.addWeighted(image, 1.7, blurred, -0.7, 0)


def _projection(d, reverse):
    # d = x_ref - x_diğer. Geçerli koordinatlar aynı satırdadır. Ters
    # harita alt piksel kaymayı en yakın sütunda doğrular. Sınır dışı
    # adayların dizi indekslemesi için kırpılması onları geçerli yapmaz.
    y = np.arange(d.shape[0])[:, None]
    x = np.arange(d.shape[1], dtype=np.float32)[None, :]
    xf = x - np.nan_to_num(d, nan=0)
    xr = np.clip(np.rint(xf).astype(np.int32), 0, d.shape[1] - 1)
    consistent = ((xf >= 0) & (xf <= d.shape[1] - 1) &
                  (np.abs(d + reverse[y, xr]) <= 1))
    return y, xr, consistent


def _census3(gray):
    # 8 komşunun merkezden parlak olup olmadığını 8 bitlik bir sayıya
    # kodla. Monoton kontrast değişimi sıralamayı korursa kod da korunur.
    h, w = gray.shape
    padded = cv2.copyMakeBorder(gray, 1, 1, 1, 1, cv2.BORDER_REPLICATE)
    code = np.zeros_like(gray)
    for oy, ox in ((0, 0), (0, 1), (0, 2), (1, 0),
                   (1, 2), (2, 0), (2, 1), (2, 2)):
        brighter = padded[oy:oy+h, ox:ox+w] > gray
        code = (code << 1) | brighter.astype(np.uint8)
    return code


_BIT_COUNT = np.array([int(i).bit_count() for i in range(256)], np.uint8)


def _adaptive(left, right, ml, mr):
    # İki aday: doğrudan ve CLAHE sonrası SGBM. Her aday kendi ters
    # eşleşmesiyle sınanır. Son seçim her piksel için ilk gözlemlerdeki
    # Census kodlarından yapılır. Böylece iki aday aynı ölçekte puanlanır.
    descriptors = _census3(left), _census3(right)

    def candidate(a, b):
        d = _disparity(ml, a, b)
        reverse = _disparity(mr, b, a)
        y, xr, trusted = _projection(d, reverse)
        # XOR ile iki Census kodunda farklı olan bitleri bul. Tablodan bu bitlerin sayısını oku.
        distance = _BIT_COUNT[descriptors[0] ^ descriptors[1][y, xr]]
        return d, trusted, distance

    raw, valid_raw, cost_raw = candidate(left, right)
    equalized, valid_eq, cost_eq = candidate(
        _prefilter(left, "clahe_sgbm"), _prefilter(right, "clahe_sgbm"))
    # İki tahmin de güvenilirse, adayın en az iki komşu karşılaştırmasında
    # avantajı olsun. İkisi de doğrulanamazsa başlangıç sonucunu koru.
    swap = valid_eq & (~valid_raw | (cost_eq + 2 <= cost_raw))
    raw[swap] = equalized[swap]
    return raw


def _transfer(target, donor, d, reverse):
    # Hedef yamanın varyansı çok düşük, eşlenen kaynak yamanınki yüksekse
    # hedef bölge düşük kontrastlı veya bulanık olabilir. Bu yalnız bir
    # ipucudur: örtülme ve yüzey yansıması da fark yaratabilir.
    y, xr, valid = _projection(d, reverse)
    a = target.astype(np.float32)
    b = donor.astype(np.float32)
    ma, mb = cv2.blur(a, (7, 7)), cv2.blur(b, (7, 7))
    var_a = np.maximum(cv2.blur(a*a, (7, 7)) - ma*ma, 0)
    var_b = np.maximum(cv2.blur(b*b, (7, 7)) - mb*mb, 0)
    # Kaynak dokusunun varyansını, hedef pikselin eşleştiği sağ/sol koordinattan oku.
    donor_var = var_b[y, xr]
    use = (valid & (donor_var >= 36) & (var_a < 0.56 * donor_var)
           & (np.abs(ma - mb[y, xr]) <= 35))
    # Ortalama parlaklığı hedefte bırak; donörün yerel ayrıntısını taşı.
    # Yarım ağırlık ve ±32 gri seviye sınırı yanlış bir kopyanın etkisini sınırlar.
    aligned = ma + (b - mb)[y, xr]
    repaired = a.copy()
    repaired[use] += 0.5 * np.clip((aligned - a)[use], -32, 32)
    return np.clip(np.rint(repaired), 0, 255).astype(np.uint8)


def predict(left, right, count, method):
    """Aynı SGBM ayarlarıyla ön işleme, aday seçimi ve onarımı karşılaştır."""
    if method not in METHODS:
        raise ValueError(f"Bilinmeyen yöntem: {method}. Seçenekler: {METHODS}")
    if left.shape != right.shape or left.dtype != np.uint8 or right.dtype != np.uint8:
        raise ValueError("Girdi çifti aynı boyutta ve uint8 olmalı.")
    left, right = _gray(left), _gray(right)
    # OpenCV arama genişliğini 16'nın katı olarak bekler. Görüntüde pencereye de yer ayır.
    if count <= 0 or count % 16 or left.shape[1] <= count+9 or left.shape[0] < 9:
        raise ValueError("Arama genişliği 16'nın pozitif katı ve görüntüye uygun olmalı.")
    if method == "bm":
        # BM yerel 9x9 blokları karşılaştırır; SGBM ayrıca farklı yönlerde
        # maliyet toplar. İki yöntemde arama genişliği ve birimler ortaktır.
        matcher = cv2.StereoBM_create(numDisparities=count, blockSize=9)
        matcher.setUniquenessRatio(8)
        matcher.setSpeckleWindowSize(50)
        matcher.setSpeckleRange(2)
        matcher.setDisp12MaxDiff(1)
        return _disparity(matcher, left, right)
    ml, mr = matchers(count)
    if method == "sgbm":
        return _disparity(ml, left, right)
    if method == "adaptive_sgbm":
        return _adaptive(left, right, ml, mr)
    if method in ("transfer_sgbm", "iterative_sgbm"):
        d = _disparity(ml, left, right)
        reverse = _disparity(mr, right, left)
        # İki onarım da ilk çiftten beslenir. Bozulan kameranın tarafını
        # bilmeye gerek kalmaz. Bir turun ardından disparite yeniden hesaplanır.
        a = _transfer(left, right, d, reverse)
        b = _transfer(right, left, reverse, d)
        updated = _disparity(ml, a, b)
        if method == "transfer_sgbm":
            return updated
        # İkinci tur: geometriyi güncel görüntülerden, donör dokusunu ise
        # ilk gözlemden al. Böylece ilk turda kopyalanan doku karşı
        # kameraya geri taşınmaz. Her iki taraf aynı turdan hesaplanır.
        reverse_updated = _disparity(mr, b, a)
        a2 = _transfer(a, right, updated, reverse_updated)
        b2 = _transfer(b, left, reverse_updated, updated)
        return _disparity(ml, a2, b2)
    # Her iki kameraya aynı ön işlemi uygula ve baz yöntemle aynı SGBM ayarlarını kullan.
    return _disparity(ml, _prefilter(left, method), _prefilter(right, method))
