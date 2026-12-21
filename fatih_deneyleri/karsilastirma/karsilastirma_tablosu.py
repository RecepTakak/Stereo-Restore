"""Her Fatih kolunu ortak MGSR ölçümü ve aynı veri kümesine ait yayın değerleriyle yan yana getir."""
import argparse
import csv
from pathlib import Path

from fatih_deneyleri.run_benchmark import write_csv


# Bartolomei ve ark., CVPR 2025, Tablo 2. All sütunu; sırasıyla
# RAFT-Stereo ve Stereo Anywhere. Bunlar yazarların rapor ettiği değerlerdir.
PAPER = {"middlebury2014": (11.15, 6.96), "middlebury2021": (12.05, 7.97),
         "eth3d": (2.59, 1.66), "kitti2012": (4.80, 3.90), "kitti2015": (5.44, 3.93)}
LINK = "https://arxiv.org/html/2412.04472v2#S5.T2"
HCS_LINK = "https://doi.org/10.2352/ISSN.2470-1173.2021.2.SDA-059"


def combine(path, grid):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    baseline = {r["dataset"]: r for r in rows if r["method"] == "mgsr"}
    for r in rows:
        if r["method"] == "mgsr":
            continue
        ds = r["dataset"]
        ref = baseline[ds]
        if ref["pairs"] != r["pairs"]:
            raise ValueError(f"Eşlenmemiş çift sayısı: {ds}/{r['method']}")
        yield dict(dataset=ds, condition="clean", grid=grid, pairs=r["pairs"],
                   metric=f"All Bad-{r['threshold_px']} (%)", fatih_method=r["method"],
                   fatih_local_pct=r["bad_macro_pct"], recep_mgsr_local_pct=ref["bad_macro_pct"],
                   paired_fatih_minus_mgsr_pp=r["delta_mgsr_pp"],
                   fatih_coverage_pct=r["coverage_macro_pct"], mgsr_coverage_pct=ref["coverage_macro_pct"],
                   wins_vs_mgsr=r["wins_mgsr"], ties_vs_mgsr=r["ties_mgsr"], losses_vs_mgsr=r["losses_mgsr"],
                   raft_published_in_bartolomei_pct=PAPER[ds][0],
                   stereo_anywhere_published_pct=PAPER[ds][1], table2_url=LINK,
                   hcs_published_bad02_pct=30.72 if ds=="middlebury2014" else "",
                   hcs_table5_url=HCS_LINK if ds=="middlebury2014" else "",
                   comparison_status="Eşlenmiş yerel fark yalnız Fatih-MGSR arasındadır. Yayın değerleri dış referanstır.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=Path(__file__).parent/"results"/"ortak_test")
    directory = parser.parse_args().dir
    rows = [*combine(directory/"summary.csv", "max_width_384"),
            *combine(directory/"h_ozet.csv", "native_MiddEval3_trainingH")]
    write_csv(directory/"fatih_recep_makaleler.csv", rows)
