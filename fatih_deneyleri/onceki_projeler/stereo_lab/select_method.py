"""Bir fiziksel ortamı tamamen dışarıda tutarak yöntem seçimini sınar.

Kullanım: python select_method.py results/measurements.csv results/held_out.csv
Bu adım, test sahnesinin referans disparitesini yöntemi seçmek için kullanmaz.
"""
import argparse
import csv
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean


def environment(dataset, scene):
    # ETH3D'de örneğin delivery_area_1l ve delivery_area_2s aynı ortamdan
    # çekimlerdir. Birini geliştirme, diğerini test tarafına koymak iyimser olur.
    name = re.sub(r"_\d+[ls]$", "", scene) if "eth" in dataset.lower() else scene
    return dataset, name


def evaluate(source, output):
    # Önce her sahnenin koşullarını ortala. Tüm pikselleri havuzlamak yoğun
    # referansı olan sahneleri otomatik olarak daha etkili hale getirirdi.
    conditions = defaultdict(dict)
    with source.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["region"] != "all":
                continue
            key = row["dataset"], row["scene"], row["method"]
            case = row["case"]
            # Temiz çiftte sağ ve sol bozulma seçenekleri aynı girdiyi temsil eder. Tek koşul say.
            view = "same" if case == "clean" else row["views"]
            conditions[key][case, view] = float(row["bad2_pct"])
    if not conditions:
        raise ValueError("Tüm görüntü için ölçüm bulunamadı.")

    grouped = defaultdict(lambda: defaultdict(list))
    for (dataset, scene, method), values in conditions.items():
        grouped[environment(dataset, scene)][method].append(mean(values.values()))
    if len(grouped) < 2:
        raise ValueError("Yöntem seçimi için en az iki bağımsız ortam gerekiyor.")
    # Adil seçim için yalnız her ortamda ölçülmüş yöntemleri aday listesine al.
    methods = set.intersection(*(set(scores) for scores in grouped.values()))
    if "sgbm" not in methods:
        raise ValueError("Her ortamda sgbm referans sonucu gereklidir.")

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["dataset", "held_out_environment", "selected_method",
                         "validation_bad2_pct", "test_selected_bad2_pct",
                         "test_sgbm_bad2_pct", "delta_percentage_points"])
        for held, test in sorted(grouped.items()):
            # Başka ortamlarda ortalama Bad-2 en düşük olan yöntem seçilir.
            # Eşitlikte daha basit olan SGBM tercih edilir. Karar verildikten
            # sonra dışarıda bırakılan ortamın hatasına ilk kez bakılır.
            validation = {m: mean(mean(v[m]) for k, v in grouped.items() if k != held)
                          for m in methods}
            best = min(methods, key=lambda m: (validation[m], m != "sgbm", m))
            error, baseline = mean(test[best]), mean(test["sgbm"])
            writer.writerow([*held, best, validation[best], error, baseline, error-baseline])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    evaluate(args.source, args.output)
