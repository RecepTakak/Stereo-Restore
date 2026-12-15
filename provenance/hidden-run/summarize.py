"""Summarise the single hidden evaluation (results/work/hidden/results). Run from the project root.

    python results/work/hidden/summarize.py [results folder]

Bad2 in percent, lower is better. For each group and version: pair count, raw and restored means for
SGBM and StereoBM, edited pairs, better / tied / worse against raw, worst loss, healthy-partner edits,
and a 95% bootstrap interval of the SGBM gain that resamples whole physical scenes (seed 19631).
"""
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

FOLDER = Path(sys.argv[1] if len(sys.argv) > 1 else "results/work/hidden/results")
VERSIONS = ("dec13", "field14", "field15b")
KEY = ("scene", "frame", "kind", "level", "views")
SIDES = ("left", "right")


def load(path):
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    data = {tuple(r[k] for k in KEY): r for r in rows}
    assert len(data) == len(rows), path
    return data


def physical(scene):
    return re.sub(r"\d+$", "", scene)


def groups(suite, key):
    scene, frame, kind, level, side = key
    if suite == "princeton":
        day = frame.split("/")[0]
        yield kind
        yield f"{kind}/{day}"
        yield f"{kind}/{scene}"
        if kind != "clear":
            yield f"{kind}/{'rain' if level.startswith('rain') else 'fog'}"
    elif suite == "m2021":
        yield "all matched settings"
        yield f"lighting {kind}"
    else:
        yield "all exposure pairs"
        yield f"varied camera {side}"
        yield f"lighting {kind}"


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


def report(suite):
    tables = {v: load(FOLDER / f"{suite}_{v}.csv") for v in VERSIONS if (FOLDER / f"{suite}_{v}.csv").exists()}
    if not tables:
        return
    base = next(iter(tables.values()))
    for v, t in tables.items():
        assert t.keys() == base.keys(), (suite, v)
        for k in base:
            for m in ("sgbm", "bm"):
                assert t[k][f"raw_{m}_bad2"] == base[k][f"raw_{m}_bad2"], (suite, v, k)
    grouped = defaultdict(list)
    for k in base:
        for g in groups(suite, k):
            grouped[g].append(k)
    print(f"\n## {suite}: {len(base)} pairs, versions {', '.join(tables)}")
    print(f"{'group':28}{'n':>5} {'version':9}{'SGBM raw->after':>17}{'BM raw->after':>16}{'edit':>6}"
          f"{'SGBM b/t/w':>14}{'worst':>7}{'BM b/t/w':>14}{'worst':>7}{'partner':>8}{'SGBM gain 95%':>17}")
    for g, keys in grouped.items():
        for v, t in tables.items():
            out = []
            for m in ("sgbm", "bm"):
                raw = np.array([float(t[k][f"raw_{m}_bad2"]) for k in keys])
                aft = np.array([float(t[k][f"auto_{m}_bad2"]) for k in keys])
                d = raw - aft
                out.append((raw.mean(), aft.mean(), (d > 0).sum(), (d == 0).sum(), (d < 0).sum(), max(0, -d.min()), d))
            edits = sum(changed(t[k], "left") or changed(t[k], "right") for k in keys)
            partner = sum(k[4] in SIDES and changed(t[k], "right" if k[4] == "left" else "left") for k in keys)
            scenes = [k[0] if suite == "princeton" else physical(k[0]) for k in keys]
            lo, hi = interval(scenes, out[0][6])
            (sr, sa, sb, st, sw, sl, _), (br, ba, bb, bt, bw, bl, _) = out
            print(f"{g:28}{len(keys):5} {v:9}{sr:8.2f}->{sa:6.2f} {br:7.2f}->{ba:6.2f}{edits:6}"
                  f"{f'{sb}/{st}/{sw}':>14}{sl:7.2f}{f'{bb}/{bt}/{bw}':>14}{bl:7.2f}{partner:8}"
                  f"{f'{lo:+.2f}..{hi:+.2f}':>17}")


if __name__ == "__main__":
    for suite in ("princeton", "m2021", "cross"):
        report(suite)
