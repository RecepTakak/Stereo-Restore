# MGSR: Match-Gated Stereo Restoration

MGSR cleans a rectified stereo pair **before** a standard matcher such as OpenCV SGBM. It is classical: no deep learning, no training and no defect label. When it finds no evidence of damage, it returns the pair unchanged.

## How it works

1. **Repair each camera.** Fix clipped samples, blur, noise and a lifted dark level (veil), but only where evidence is found.
2. **Use the healthy camera as the reference.** Where one image has lost contrast or detail (fog, rain, a wet lens, a different exposure), adjust it toward its partner. Matches that agree in both directions decide how much.
3. **Check every patch repair.** A patch repair corrects contrast, brightness and colour from matched patches. Keep it only if the two images then match better by a clear margin. Otherwise, throw it away. The other repairs have their own evidence tests.

Step 3 gives the name. Details: [docs/METHOD.md](docs/METHOD.md).

## Main result

Hidden test, run once on unseen scenes. SGBM Bad2 is the % of pixels with a missing or > 2 px wrong disparity. Lower is better.

| Pairs | Raw | MGSR | Change | Pairs worse |
|---|---:|---:|---:|---:|
| Princeton fog/rain, one bad camera (1,520) | 73.32 | **66.58** | −6.74 | 11 (≤ 0.41) |
| ↳ by day (760) | 65.24 | **52.38** | −12.86 | 0 |
| ↳ by night (760) | 81.39 | 80.78 | −0.61 | 11 |
| Princeton, both cameras clear (40) | 43.87 | 43.87 | 0 | 0 edits |
| Princeton, both cameras bad (760) | 69.77 | 69.77 | 0 | 1 |
| Middlebury 2021, different exposures (344) | 73.96 | **61.19** | −12.77 | 13 |
| Middlebury 2021, same setting (355) | 57.90 | 57.70 | −0.20 | 8 |

StereoBM also improves: Princeton one bad camera 86.60 → 80.92, with no pair worse. More tables and comparisons: [docs/RESULTS.md](docs/RESULTS.md).

## Quick start

Install (Python 3.13, pinned packages):

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Restore one pair and compare SGBM before and after. `--ndisp` is the disparity range in pixels. `--out` must be a new folder.

```powershell
.venv\Scripts\python run.py left.png right.png --ndisp 64 --out out/pair1
```

From Python:

```python
from methods import auto_restore
left2, right2 = auto_restore(left, right, {"ndisp": 64})
```

Run the tests and the integrity check:

```powershell
.venv\Scripts\python -m unittest discover -s tests
.venv\Scripts\python provenance/check.py
```

## Reproduce the benchmarks

Download the data first ([data/README.md](data/README.md)). Then:

```powershell
.venv\Scripts\python eval/princeton.py results/new/princeton.csv
.venv\Scripts\python eval/middlebury.py m2014 results/new/m2014.csv
.venv\Scripts\python eval/summarize.py princeton results/new/princeton.csv
```

## Repository layout

| Path | Contents |
|---|---|
| `methods/` | MGSR itself: five source files, byte-identical to the freeze. |
| `run.py` | Command-line example. |
| `eval/` | Princeton and Middlebury evaluation, and summary tables with bootstrap intervals. |
| `tests/` | 19 unit tests. |
| `results/` | Result CSVs: `hidden/` (the one-time test) and `development/`. |
| `report/` | Draft of the final report (PDF and Word, needs human review), and its extra tests with their scores. |
| `examples/` | Before/after disparity and error maps for four pairs. |
| `docs/` | [METHOD](docs/METHOD.md) · [RESULTS](docs/RESULTS.md) · [EXPERIMENTS](docs/EXPERIMENTS.md) · [PROTOCOL](docs/PROTOCOL.md) · [LITERATURE](docs/LITERATURE.md) · [OPEN_QUESTIONS](docs/OPEN_QUESTIONS.md) |
| `data/` | Download instructions only. No dataset files. |
| `provenance/` | Freeze record, frozen archive and hidden-run records. |

## Limits

- Large gains need **one** healthy camera. Little effect at night. No effect when both cameras have the same weather.
- Not loss-free on unseen data: a few small losses, and some edits to same-setting pairs.
- The gain depends on the matcher. It is largest for SGBM.
- CPU research code: several seconds per pair.
- Flare, dirt, noise and blur were tested on synthetic damage only.
- The hidden data is now used. A new version needs a new hidden set ([docs/PROTOCOL.md](docs/PROTOCOL.md)).

## Version

MGSR was frozen on 15 December 2026 as development version **field15b**. Record and result file names keep the `field15b` tag. BBL 558E course project, 2026.

## Licence

No licence has been chosen yet. Datasets keep their own licences. See [data/README.md](data/README.md).
