"""Doğrultulmuş stereo çiftler için görüntü onarımı ve sabit SGBM deneyleri.

Bir StereoExperiment nesnesi bir görüntü çiftini temsil eder. predict(), özgün
girdinin piksel biriminde sol disparite üretir. NaN tahminin geçersiz olduğunu
gösterir. Yöntemlere bozulma konumu, türü ve gerçek disparite girmez.
"""
from functools import cached_property

import cv2
import numpy as np


FIXED = ("clahe", "normalize", "bilateral", "unsharp")
DETAIL_ARMS = ("own_detail", "donor_detail", "donor_opening")
NEW_ARMS = ("blur_transfer", "exposure", "exposure_blur")
BLUR_SIGMAS = (0.8, 1.5, 2.5)  # Çalışma çözünürlüğünde ek Gaussian bulanıklık.
FINAL_METHODS = ("exposure_blur", "exposure", "transfer_1", "transfer_2", "transfer_3")


def method_names(rounds=3):
    """Geniş deneyin özgün SGBM kolları; arşiv betiklerinin sözleşmesi."""
    if not isinstance(rounds, (int, np.integer)) or not 1 <= rounds <= 20:
        raise ValueError("Tur sayısı 1 ile 20 arasında tam sayı olmalıdır.")
    return ("raw", *FIXED, *(f"transfer_{k}" for k in range(1, rounds + 1)),
            *DETAIL_ARMS, *NEW_ARMS)


def experiment_methods(profile="final", rounds=None):
    """Normal çalışmada seçilmiş beşi, açıkça istenirse tüm adayları verir."""
    if profile == "final":
        if rounds is not None:
            raise ValueError("--rounds yalnızca --profile all ile kullanılır; final 1–3 tur içerir.")
        return FINAL_METHODS
    if profile == "all":
        return (*method_names(3 if rounds is None else rounds), "edge_median")
    raise ValueError(f"Bilinmeyen deney profili: {profile}")


def predict_method(experiment, method):
    """Geniş taramanın ek son işlem modülünü yalnız ihtiyaç olduğunda yükler."""
    if method == "edge_median":
        from .ek_yontem import edge_weighted_median
        return edge_weighted_median(experiment.images[0], experiment.raw)
    return experiment.predict(method)


def _gray(image):
    if image.dtype != np.uint8:
        raise ValueError("Görüntü uint8 olmalıdır.")
    if image.ndim == 2:
        return np.ascontiguousarray(image)
    if image.ndim == 3 and image.shape[2] == 3:
        return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    raise ValueError("Gri veya üç kanallı BGR görüntü bekleniyor.")


def _byte(image):
    return np.clip(np.rint(image), 0, 255).astype(np.uint8)


def _mean(image, size):
    return cv2.blur(image, (size, size))


def _normalize(image):
    """Ders deneyindeki 9x9 yerel ortalama/varyans normalizasyonu."""
    x = image.astype(np.float32)
    mean = _mean(x, 9)
    std = np.sqrt(np.maximum(_mean(x*x, 9) - mean*mean, 0))
    return np.clip(128 + 32*(x-mean)/np.maximum(std, 8), 0, 255).astype(np.uint8)


def _filtered(image, name):
    if name == "normalize":
        return _normalize(image)
    if name == "clahe":
        return cv2.createCLAHE(clipLimit=2, tileGridSize=(8, 8)).apply(image)
    if name == "bilateral":
        return cv2.bilateralFilter(image, 5, 25, 3)
    if name == "unsharp":
        smooth = cv2.GaussianBlur(image, (0, 0), 1.1)
        return cv2.addWeighted(image, 1.7, smooth, -0.7, 0)
    raise ValueError(f"Bilinmeyen filtre: {name}")


def _edge(image):
    dx = cv2.Sobel(image, cv2.CV_32F, 1, 0, scale=0.125)
    dy = cv2.Sobel(image, cv2.CV_32F, 0, 1, scale=0.125)
    return _mean(cv2.magnitude(dx, dy), 7)


def _disparity(engine, target, donor):
    d = engine.compute(target, donor).astype(np.float32) / 16
    d[d < engine.getMinDisparity()] = np.nan
    return d


def _geometry(forward, backward):
    """Sol ve sağ referans için işaretli x_donör = x_hedef - d eşlemesini hazırla."""
    h, w = forward.shape
    rows = np.arange(h)[:, None]
    columns = np.arange(w, dtype=np.float32)[None, :] - np.nan_to_num(forward)
    nearest = np.rint(columns).astype(np.int32).clip(0, w-1)
    valid = ((columns >= 0) & (columns <= w-1) &
             (np.abs(forward + backward[rows, nearest]) <= 1))
    return rows, nearest, valid


def _variance_transfer(target, donor, geometry):
    """Eski transfer_sgbm kolu: düşük varyanslı hedefe donörün yerel ayrıntısını ekler."""
    y, x, valid = geometry
    a, b = target.astype(np.float32), donor.astype(np.float32)
    ma, mb = _mean(a, 7), _mean(b, 7)
    va = np.maximum(_mean(a*a, 7) - ma*ma, 0)
    vb = np.maximum(_mean(b*b, 7) - mb*mb, 0)[y, x]
    use = valid & (vb >= 36) & (va < 0.56*vb) & (np.abs(ma - mb[y, x]) <= 35)
    delta = ma + (b - mb)[y, x] - a
    # İlk projede aritmetik float32 olduğundan yarım seviyedeki yuvarlamayı koru.
    correction = np.float32(0.5) * np.clip(delta, -32, 32)
    return _byte(a + use * correction)


def _blur_fit(target, donor, geometry):
    """Hizalı yamalarda bağıl Gaussian sigma ve aktarılabilecek bant ayrıntısını kestirir.

    Donöre sırayla üç ek bulanıklık uygular. Hedefle yerel normalize korelasyonu
    gerçekten artıran seçeneği arar. Bu, sahnenin mutlak optik PSF ölçümü değildir.
    Karşı görüntü de bulanıksa veya eşleşme desteklenmiyorsa sigma sıfır kalır.
    """
    y, x, valid = geometry
    a, b = target.astype(np.float32), donor.astype(np.float32)
    weights = valid.astype(np.float32)
    mass = _mean(weights, 11)
    inv_mass = 1 / np.maximum(mass, 1e-5)
    mean_a = _mean(a * weights, 11) * inv_mass
    var_a = np.maximum(_mean(a*a*weights, 11) * inv_mass - mean_a*mean_a, 0)

    def correlation(aligned):
        mean_b = _mean(aligned*weights, 11) * inv_mass
        var_b = np.maximum(_mean(aligned*aligned*weights, 11) * inv_mass - mean_b*mean_b, 0)
        cov = _mean(a*aligned*weights, 11) * inv_mass - mean_a*mean_b
        return cov / np.sqrt(np.maximum(var_a*var_b, 1)), var_b

    original = b[y, x]
    base_score, var_b = correlation(original)
    best = base_score.copy()
    chosen = np.zeros_like(a)
    band = np.zeros_like(a)
    for sigma in BLUR_SIGMAS:
        smooth = cv2.GaussianBlur(b, (0, 0), sigma)[y, x]
        score, _ = correlation(smooth)
        better = score > best
        best[better] = score[better]
        chosen[better] = sigma
        band[better] = original[better] - smooth[better]

    # Eşleşme desteği, doku ve asgari uyum kazanımı olmayan yerler korunur.
    # Mutlak parlaklık farkı tek başına Gaussian bulanıklık kanıtı sayılmaz.
    use = (valid & (mass >= 0.65) & (var_a >= 9) & (var_b >= 36) &
           (best >= 0.70) & (best - base_score >= 0.04))
    chosen[~use] = 0
    repaired = _byte(a + 0.6 * use * np.clip(band, -36, 36))
    return repaired, chosen


def _exposure_pair(pair, geometry):
    """Güvenilir stereo eşleşmelerinden sağdan sola tek bir gri-seviye dönüşümü öğrenir.

    Sol kamera fotometrik referanstır. Geometrik referans da sol olduğu için her
    iki kamerayı birden değiştirmeden sağ görünümü sola yaklaştırabiliriz.
    Dönüşüm renk, vinyet veya uzamsal olarak farklı pozlamaları tam modellemez.
    """
    left, right = pair
    y, x, valid = geometry
    # Seyrek ızgara maksimum örnek sayısını sınırlar; sağlam regresyon için
    # sağ ve sol görüntüde doymamış, eşleşmesi doğrulanmış örnekler kullanılır.
    step = max(1, int(np.ceil(np.sqrt(left.size / 30000))))
    donor = right[y, x][::step, ::step]
    target = left[::step, ::step]
    support = valid[::step, ::step] & (donor > 4) & (donor < 251) & (target > 4) & (target < 251)
    yy, xx = np.nonzero(support)
    info = dict(exposure_gain=1.0, exposure_offset=0.0, exposure_accepted=False,
                exposure_samples=int(len(xx)))
    if len(xx) < 128:
        return pair, info
    u, v = donor[support].astype(np.float64), target[support].astype(np.float64)
    # Uydurma ve kontrol farklı uzamsal bloklardadır; GT kullanılmaz.
    check = ((xx*step // 16 + yy*step // 16) % 3 == 0)
    if check.sum() < 32 or (~check).sum() < 64:
        return pair, info
    a, b = u[~check], v[~check]
    if np.ptp(np.percentile(a, [10, 90])) < 20:
        return pair, info
    gain, bias = 1.0, np.median(b-a)
    for _ in range(4):
        residual = b - (gain*a + bias)
        cutoff = max(4.0, 2.2 * np.median(np.abs(residual - np.median(residual))))
        weight = np.minimum(1, cutoff / np.maximum(np.abs(residual), 1e-6))
        ma, mb = np.average(a, weights=weight), np.average(b, weights=weight)
        slope = np.sum(weight*(a-ma)*(b-mb)) / max(np.sum(weight*(a-ma)**2), 1)
        gain = float(np.clip(slope, 0.4, 2.5))
        bias = float(np.clip(mb - gain*ma, -90, 90))
    old = np.median(np.abs(u[check] - v[check]))
    new = np.median(np.abs(gain*u[check] + bias - v[check]))
    if old-new < max(2, 0.15*old):
        return pair, info
    info.update(exposure_gain=gain, exposure_offset=bias, exposure_accepted=True)
    lut = _byte(gain*np.arange(256) + bias)
    return (left, cv2.LUT(right, lut)), info


class StereoExperiment:
    """Bir stereo çiftte tüm kollar için aynı eşleştiriciyi ve ara sonuçları paylaşır."""

    def __init__(self, left, right, num_disparities):
        self.images = _gray(left), _gray(right)
        h, w = self.images[0].shape
        if self.images[1].shape != (h, w) or h < 9:
            raise ValueError("Görüntüler aynı boyutta ve en az dokuz satır olmalıdır.")
        if num_disparities < 16 or num_disparities % 16 or w <= num_disparities + 9:
            raise ValueError("Arama genişliği 16'nın pozitif katı ve görüntüden küçük olmalıdır.")
        opts = dict(numDisparities=int(num_disparities), blockSize=5, P1=8*25, P2=32*25,
                    uniquenessRatio=8, speckleWindowSize=50, speckleRange=2,
                    disp12MaxDiff=1, preFilterCap=31, mode=cv2.STEREO_SGBM_MODE_SGBM_3WAY)
        self.engines = tuple(cv2.StereoSGBM_create(minDisparity=int(m), **opts)
                             for m in (0, 1-num_disparities))
        self._round = 0
        self._iter_pair = self.images
        self._iter_disps = {}

    def _forward(self, pair):
        return _disparity(self.engines[0], *pair)

    def _reverse(self, pair):
        return _disparity(self.engines[1], pair[1], pair[0])

    @cached_property
    def raw(self):
        return self._forward(self.images)

    @cached_property
    def _raw_geometry(self):
        reverse = self._reverse(self.images)
        return _geometry(self.raw, reverse), _geometry(reverse, self.raw)

    @cached_property
    def _normalized(self):
        return tuple(_normalize(image) for image in self.images)

    @cached_property
    def _normalized_disp(self):
        return self._forward(self._normalized)

    @cached_property
    def _guide(self):
        # Kuvvetli pozlama farkında ham eşleşme boş kalabilir. Yalnız bu
        # piksellerde iki yönde doğrulanan yerel-normalize eşleşmeyi kullan.
        reverse = self._reverse(self._normalized)
        extra = (_geometry(self._normalized_disp, reverse), _geometry(reverse, self._normalized_disp))
        output = []
        for (y, x, valid), (_, alt_x, alt_valid) in zip(self._raw_geometry, extra):
            output.append((y, np.where(valid, x, alt_x), valid | alt_valid))
        return tuple(output)

    def _iteration(self, number):
        # Aynı tur içinde iki yön eşzamanlıdır. Kaynak ayrıntısı daima özgün
        # görüntüden alınır; böylece kopyalanmış doku ikinci kez donör olmaz.
        while self._round < number:
            pair = self._iter_pair
            if self._round == 0:
                views = self._raw_geometry
            else:
                forward = self._iter_disps[self._round]
                reverse = self._reverse(pair)
                views = _geometry(forward, reverse), _geometry(reverse, forward)
            updated = tuple(_variance_transfer(pair[i], self.images[1-i], views[i])
                            for i in (0, 1))
            self._round += 1
            self._iter_pair = updated
            self._iter_disps[self._round] = self._forward(updated)
        return self._iter_disps[number]

    @cached_property
    def _detail_inputs(self):
        a, b = self.images
        y, x, valid = self._raw_geometry[0]
        donor_edge = _edge(b)[y, x]
        mask = valid & (donor_edge > 5) & (_edge(a) < 0.65*donor_edge)
        kernel = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
        opened = (cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, kernel) > 0) & mask
        af, bf = a.astype(np.float32), b.astype(np.float32)
        own = af - cv2.GaussianBlur(af, (0, 0), 1.2)
        donor = (bf - cv2.GaussianBlur(bf, (0, 0), 1.2))[y, x]
        return {"own_detail": (mask, own), "donor_detail": (mask, donor),
                "donor_opening": (opened, donor)}

    @cached_property
    def _exposure(self):
        return _exposure_pair(self.images, self._guide[0])

    def _blur(self, pair, guide):
        return tuple(_blur_fit(pair[i], pair[1-i], guide[i]) for i in (0, 1))

    @cached_property
    def _blur_results(self):
        return self._blur(self.images, self._guide)

    @cached_property
    def _adjusted_blur(self):
        adjusted, stats = self._exposure
        if not stats["exposure_accepted"]:
            return self._blur_results
        # Dönüşüm uygulandıysa güncellenen görüntülerden yeniden geometri kestir.
        d, reverse = self._forward(adjusted), self._reverse(adjusted)
        guide = _geometry(d, reverse), _geometry(reverse, d)
        return self._blur(adjusted, guide)

    def blur_estimates(self):
        """Sol ve sağ için bağıl sigma haritaları; sıfır, destekli pozitif kestirim yok demektir."""
        return tuple(result[1] for result in self._blur_results)

    def exposure_audit(self, fit_mask):
        """Görüntüden öğrenilen pozlamayı ayrı uzamsal örneklerde doğrulamayı sağlar.

        fit_mask sol görüntü ızgarasındadır. Yalnız katsayı kestirimi ve iç
        kabul kontrolünün örneklerini sınırlar; tahmin tüm çifte uygulanır.
        Deneyde kullanılacak dış kontrol pikselleri fit_mask dışında tutulur.
        """
        fit_mask = np.asarray(fit_mask)
        if fit_mask.shape != self.images[0].shape or fit_mask.dtype != np.bool_:
            raise ValueError("fit_mask sol görüntü boyutunda boolean bir maske olmalıdır.")
        y, x, valid = self._guide[0]
        pair, stats = _exposure_pair(self.images, (y, x, valid & fit_mask))
        disparity = self._forward(pair) if stats["exposure_accepted"] else self.raw
        return pair[1], stats, disparity

    def diagnostics(self):
        """Pozlama katsayısı ve seçilmiş bulanık piksellerin oranı/ortalama sigması."""
        output = dict(self._exposure[1])
        for side, field in zip(("left", "right"), self.blur_estimates()):
            use = field > 0
            output[f"blur_{side}_fraction"] = float(use.mean())
            output[f"blur_{side}_mean_sigma_selected"] = float(field[use].mean()) if use.any() else 0.0
        return output

    def predict(self, method):
        """İstenen deney kolunda sol disparite (float32, işlenen çözünürlükte px)."""
        if method == "raw":
            return self.raw
        if method == "normalize":
            return self._normalized_disp
        if method in FIXED:
            return self._forward(tuple(_filtered(im, method) for im in self.images))
        if method.startswith("transfer_") and method[9:].isdigit():
            number = int(method[9:])
            if 1 <= number <= 20:
                return self._iteration(number)
        if method in DETAIL_ARMS:
            mask, detail = self._detail_inputs[method]
            correction = np.float32(0.5) * np.clip(detail, -32, 32)
            repaired = _byte(self.images[0] + mask * correction)
            return self._forward((repaired, self.images[1]))
        if method == "exposure":
            pair, stats = self._exposure
            return self._forward(pair) if stats["exposure_accepted"] else self.raw
        if method in ("blur_transfer", "exposure_blur"):
            results = self._blur_results if method == "blur_transfer" else self._adjusted_blur
            return self._forward(tuple(result[0] for result in results))
        raise ValueError(f"Bilinmeyen yöntem: {method}")
