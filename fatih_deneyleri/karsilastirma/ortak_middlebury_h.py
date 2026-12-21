"""Middlebury 2014'ün 15 eğitim çiftinde kaynak H ızgarasında iki projeyi ölçer.

HCS'nin Tablo 5 Bad02 sütunu yalnız yayımlanmış değer olarak eşleştirilir.
HCS'nin tahmin haritası, maske dosyası veya çalıştırma kodu burada kullanılmaz.
"""
import argparse
from pathlib import Path
from statistics import mean

from .ortak_test import METHODS, run_pair, summarize
from fatih_deneyleri.run_benchmark import write_csv
from .run_recep import verify_archive, ARCHIVE
from fatih_deneyleri.stereo_data import DEFAULT_DATA, list_scenes


# Shabanian ve Balasubramanian, Electronic Imaging 2021, Tablo 5, Bad02 (%).
# Tablodaki "Jadelant", Middlebury'nin tek "Jadeplant" sahnesine karşılık gelir.
SOURCE = "https://doi.org/10.2352/ISSN.2470-1173.2021.2.SDA-059"
HCS = dict(Adirondack=21.68, ArtL=38.65, Jadeplant=37.19, Motorcycle=21.66,
           MotorcycleE=30.07, Piano=35.12, PianoL=38.48, Pipes=38.62, Playroom=34.68,
           Playtable=28.47, PlaytableP=24.83, Recycle=32.23, Shelves=33.64,
           Teddy=10.61, Vintage=33.16)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--out", type=Path, default=Path(__file__).parent / "results" / "ortak_test")
    args = parser.parse_args()
    verify_archive(ARCHIVE)
    scenes = list_scenes(args.data, "middlebury2014")
    if set(scenes) != set(HCS):
        raise ValueError("Yerel sahneler, Tablo 5'te adlandırılan 15 sahneyle uyuşmuyor.")
    manifests, rows, wide = [], [], []
    for i, scene in enumerate(scenes, 1):
        manifest, scores = run_pair((args.data, "middlebury2014", scene, 0))
        if manifest["scale"] != 1 or len(scores) != len(METHODS):
            raise ValueError("H ızgarası veya yöntem sayısı uyuşmuyor.")
        manifests.append(manifest)
        rows.extend(scores)
        values = {r["method"]: r["bad_pct"] for r in scores}
        wide.append(dict(scene=scene, hcs_published_bad02=HCS[scene],
                         **values, source=SOURCE, table=5))
        print(f"{i}/15 {scene}", flush=True)
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "h_manifest.csv", manifests)
    write_csv(args.out / "h_ciftler.csv", rows)
    write_csv(args.out / "h_ozet.csv", list(summarize(rows)))
    # Yayındaki AVG satırı yuvarlanmış sahne yüzdelerinden yeniden hesaplanmaz.
    wide.append(dict(scene="AVG", hcs_published_bad02=30.72,
                     **{name: mean(r[name] for r in wide) for name in METHODS},
                     source=SOURCE, table=5))
    write_csv(args.out / "hcs_eslesmesi.csv", wide)


if __name__ == "__main__":
    main()
