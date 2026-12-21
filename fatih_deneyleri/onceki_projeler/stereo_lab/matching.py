"""SGBM + iki yönlü doğrulama; GT yalnızca değerlendirme modülünde kullanılır."""
import cv2
import numpy as np


def gray(image):
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def matchers(count):
    # Tek kanallı 5x5 pencere için OpenCV'nin P1/P2 başlangıç ayarları.
    opts = dict(numDisparities=count, blockSize=5, P1=8*25, P2=32*25,
                uniquenessRatio=8, speckleWindowSize=50, speckleRange=2,
                disp12MaxDiff=1, preFilterCap=31, mode=cv2.STEREO_SGBM_MODE_SGBM_3WAY)
    # Sol referansta x_sol − x_sağ pozitiftir. Ters eşleştirmede aynı mesafe için işaret değişir.
    return tuple(cv2.StereoSGBM_create(minDisparity=m, **opts) for m in (0, 1-count))


def disparity(matcher, ref, other):
    # OpenCV kaymayı 16 ile çarparak saklar. Hesaplamalardan önce piksel birimine geri dön.
    d = matcher.compute(gray(ref), gray(other)).astype(np.float32) / 16
    d[d < matcher.getMinDisparity()] = np.nan
    return d


def repair(target, donor, d, reverse, damage, donor_damage):
    # d işaretlidir: hem sol hem sağ referansta karşı koordinat x - d olur.
    y, x = np.indices(d.shape)
    xf = x - np.nan_to_num(d)
    xr = np.clip(np.rint(xf).astype(int), 0, d.shape[1]-1)
    inside = (xf >= 0) & (xf <= d.shape[1]-1)
    consistent = np.abs(d + reverse[y, xr]) <= 1
    # Donörün orijinal, sağlam bir bölgesinde yerel doku ve benzer ortalama parlaklık ara.
    a, b = gray(target).astype(np.float32), gray(donor).astype(np.float32)
    ma, mb = cv2.blur(a, (5, 5)), cv2.blur(b, (5, 5))
    var_b = cv2.blur(b*b, (5, 5)) - mb*mb
    # Maske sınırını genişlet: kaynak yamasının bir kısmı hasarlıysa merkez pikseli de ele.
    donor_risk = cv2.dilate(donor_damage.astype(np.uint8), np.ones((5, 5), np.uint8))
    use = (damage & inside & consistent & (donor_risk[y, xr] == 0) &
           (var_b[y, xr] > 16) & (np.abs(ma - mb[y, xr]) < 28))
    # Alt piksel örnekleme ve kısmi harmanlama, tek yanlış eşleşmenin etkisini sınırlar.
    sample = cv2.remap(donor, xf.astype(np.float32), y.astype(np.float32), cv2.INTER_LINEAR)
    result = target.copy()
    result[use] = cv2.addWeighted(target, 0.5, sample, 0.5, 0)[use]
    return result, use


def corrupt(image, kind, level, mask, rng):
    result = image.copy()
    if kind == "noise":
        changed = np.clip(image + rng.normal(0, level, image.shape), 0, 255).astype(np.uint8)
    elif kind == "blur":
        changed = cv2.GaussianBlur(image, (0, 0), level)
    else:
        return result
    # Yalnız deney maskesinin kapsadığı alanı değiştir ki çevresi kontrol bölgesi olarak kalsın.
    result[mask] = changed[mask]
    return result
