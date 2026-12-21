"""15 deney kolunu ortak doğruluk ölçüleriyle sırala ve ilk beşi işaretle.

Girdi, önceki 15 adayın tam taramasındaki çift düzeyi kayıttır. Varsayılan
beşli ile üretilen yeni sonuçlar bu arşivin yerine geçmez. Seçim ve raporlama
aynı sahneleri kullandığı için bu sıralama bağımsız test performansı değildir.
"""
import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import fmean

from .run_benchmark import write_csv


ROOT = Path(__file__).resolve().parent
# Yüzdeleri ve pikselleri toplamak yerine, önce kendi birimlerinde sıralarız.
METRICS = {"bad_pct": 1, "coverage_pct": -1, "mae_valid_px": 1}
CONDITION_REGION = {"clean": "all", "blur": "roi", "contrast": "roi",
                    "noise": "roi", "exposure": "all", "mixed": "roi"}


def rank_with_ties(values):
    """Eşit ölçümler işgal ettikleri sıraların ortalamasını alır (1 en iyi)."""
    # Makine hassasiyetinden küçük farklar yöntemler arasında sıra yaratmasın.
    rounded = {method: round(value, 9) for method, value in values.items()}
    positions = defaultdict(list)
    for position, value in enumerate(sorted(rounded.values()), 1):
        positions[value].append(position)
    return {method: fmean(positions[value]) for method, value in rounded.items()}


def evaluate_candidates(path):
    """Aynı sahne ve referans desteğini kontrol edip önce hücre bazında sırala."""
    cells = defaultdict(lambda: defaultdict(dict))
    references = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            condition = row["condition"]
            if row["region"] != CONDITION_REGION[condition]:
                continue
            dataset, scene, method = row["dataset"], row["scene"], row["method"]
            key = dataset, condition
            case = dataset, condition, scene
            support = tuple(int(row[x]) for x in ("width", "height", "n_gt"))
            if support[-1] <= 0 or references.setdefault(case, support) != support:
                raise ValueError(f"Referans desteği uyuşmuyor: {case}")
            samples = cells[key][method]
            if scene in samples:
                raise ValueError(f"Yinelenen satır: {case}, {method}")
            samples[scene] = {k: float(row[k]) for k in METRICS}

    if not cells:
        raise ValueError("Karşılaştırılabilir ölçüm bulunamadı.")
    methods = set(next(iter(cells.values())))
    datasets = {dataset for dataset, _ in cells}
    if len(methods) != 15 or set(cells) != {(d, c) for d in datasets for c in CONDITION_REGION}:
        raise ValueError("Seçim için 15 adayın altı koşuldaki tam taraması gerekir.")
    ranks = {m: defaultdict(list) for m in methods}
    scenes_by_dataset = {}
    for (dataset, condition), candidates in cells.items():
        if candidates.keys() != methods:
            raise ValueError(f"Eksik aday: {dataset}, {condition}")
        scenes = set(next(iter(candidates.values())))
        if scenes != scenes_by_dataset.setdefault(dataset, scenes):
            raise ValueError(f"Koşullarda farklı sahneler: {dataset}")
        if any(samples.keys() != scenes for samples in candidates.values()):
            raise ValueError(f"Yöntemlerde farklı sahneler: {dataset}, {condition}")
        for metric, direction in METRICS.items():
            # Her sahne kendi kümesi içinde eşit ağırlık alır. Ardından beş veri
            # kümesini eşit ağırlıklandırmak KITTI'nin büyüklük avantajını giderir.
            values = {m: direction * fmean(x[metric] for x in samples.values())
                      for m, samples in candidates.items()}
            for m, rank in rank_with_ties(values).items():
                ranks[m][metric].append(rank)
    result = []
    for method, scores in ranks.items():
        bad, coverage, mae = (fmean(scores[k]) for k in METRICS)
        result.append(dict(method=method, mean_rank=fmean([bad, coverage, mae]),
                           bad_rank=bad, coverage_rank=coverage, mae_rank=mae,
                           dataset_condition_cells=len(cells), observations=len(references)))
    # Yalnız bileşik puan tam eşitse önce hata sırası, sonra yöntem adı belirler.
    result.sort(key=lambda r: (r["mean_rank"], r["bad_rank"], r["method"]))
    return [dict(rank=i, **row, selected=int(i <= 5)) for i, row in enumerate(result, 1)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=Path, default=ROOT / "results" / "full" / "pairs.csv")
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "yontem_siralamasi.csv")
    args = parser.parse_args()
    ranking = evaluate_candidates(args.pairs)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_csv(args.out, ranking)
    for row in ranking[:5]:
        print(f"{row['rank']}. {row['method']}: {row['mean_rank']:.4f}")
