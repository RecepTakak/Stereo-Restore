"""Summarise result CSVs of one suite, one column block per CSV (for example one per version).

    python eval/summarize.py princeton results/hidden/princeton_*.csv
    python eval/summarize.py cross results/hidden/cross_field15b.csv

Bad2 in percent, lower is better. For each group and CSV: pair count, raw and restored means for
SGBM and StereoBM, edited pairs, better / tied / worse against raw, worst loss, edits to the healthy
camera, and a 95% bootstrap interval of the SGBM gain that resamples whole physical scenes
(10,000 draws, seed 19631). All CSVs given must hold the same pairs with the same raw scores.
"""
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

KEY = ("scene", "frame", "kind", "level", "views")
SIDES = ("left", "right")
SUITES = ("princeton", "m0506", "m2014", "m2021", "cross")


def load(path):
    with Path(path).open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    data = {tuple(r[k] for k in KEY): r for r in rows}
    if len(data) != len(rows):
        raise ValueError(f"Duplicate pairs in {path}")
    return data


def physical(suite, scene):
    """Princeton scenes are physical scenes. Middlebury names that differ only by a trailing
    E/L/P variant letter or a number (artroom1, artroom2) are grouped as one physical scene."""
    if suite == "princeton":
        return scene
    return re.sub(r"\d+$", "", re.sub(r"(?<=[a-z0-9])[ELP]$", "", scene))


def groups(suite, key):
    scene, frame, kind, level, side = key
    if suite == "princeton":
        yield kind
        yield f"{kind}/{frame.split('/')[0]}"
        yield f"{kind}/{scene}"
        if kind != "clear":
            yield f"{kind}/{'rain' if level.startswith('rain') else 'fog'}"
    elif suite == "m2021":
        yield "all matched settings"
        yield f"lighting {kind}"
    elif suite == "cross":
        yield "all exposure pairs"
        yield f"varied camera {side}"
        yield f"lighting {kind}"
    else:
        yield "all"
        yield kind


def interval(scenes, delta):
    _, idx = np.unique(scenes, return_inverse=True)
    count = np.bincount(idx)
    if len(count) < 2:
        return float("nan"), float("nan")
    sums = np.bincount(idx, weights=delta)
    draws = np.random.default_rng(19631).integers(len(count), size=(10000, len(count)))
    return tuple(np.quantile(sums[draws].sum(1) / count[draws].sum(1), [0.025, 0.975]))


def changed(row, side):
    return row[f"changed_{side}"] in ("True", "1")


def report(suite, paths):
    tables = {Path(p).stem: load(p) for p in paths}
    base = next(iter(tables.values()))
    for name, t in tables.items():
        if t.keys() != base.keys() or any(t[k][f"raw_{m}_bad2"] != base[k][f"raw_{m}_bad2"]
                                          for k in base for m in ("sgbm", "bm")):
            raise ValueError(f"{name} does not hold the same raw pairs as the first CSV")
    grouped = defaultdict(list)
    for k in base:
        for g in groups(suite, k):
            grouped[g].append(k)
    print(f"## {suite}: {len(base)} pairs; {', '.join(tables)}")
    print(f"{'group':28}{'n':>5} {'csv':22}{'SGBM raw->after':>17}{'BM raw->after':>16}{'edit':>6}"
          f"{'SGBM b/t/w':>14}{'worst':>7}{'BM b/t/w':>14}{'worst':>7}{'partner':>8}{'SGBM gain 95%':>17}")
    for g, keys in grouped.items():
        for name, t in tables.items():
            out = []
            for m in ("sgbm", "bm"):
                raw = np.array([float(t[k][f"raw_{m}_bad2"]) for k in keys])
                after = np.array([float(t[k][f"auto_{m}_bad2"]) for k in keys])
                d = raw - after
                out.append((raw.mean(), after.mean(), (d > 0).sum(), (d == 0).sum(), (d < 0).sum(),
                            max(0, -d.min()), d))
            edits = sum(changed(t[k], "left") or changed(t[k], "right") for k in keys)
            partner = sum(k[4] in SIDES and changed(t[k], "right" if k[4] == "left" else "left") for k in keys)
            lo, hi = interval([physical(suite, k[0]) for k in keys], out[0][6])
            (sr, sa, sb, st, sw, sl, _), (br, ba, bb, bt, bw, bl, _) = out
            print(f"{g:28}{len(keys):5} {name[:21]:22}{sr:8.2f}->{sa:6.2f} {br:7.2f}->{ba:6.2f}{edits:6}"
                  f"{f'{sb}/{st}/{sw}':>14}{sl:7.2f}{f'{bb}/{bt}/{bw}':>14}{bl:7.2f}{partner:8}"
                  f"{f'{lo:+.2f}..{hi:+.2f}':>17}")


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in SUITES:
        sys.exit(__doc__)
    report(sys.argv[1], sys.argv[2:])
