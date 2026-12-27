# Results

All scores are **Bad2**: the percentage of pixels with known true depth where the matcher gives no answer or is more than 2 original pixels wrong. **Lower is better.** Each score is the mean of per-pair percentages. "Better / tied / worse" counts pairs against the unedited input ("raw"). The same matcher settings are used before and after.

There are two kinds of evidence:

- **Hidden test.** Data that no version saw during development. It was run once, after the freeze. This is the main result.
- **Development.** Data that informed design choices. These numbers are optimistic.

## Hidden test (run once, 15 Dec 2026)

Procedure: [PROTOCOL.md](PROTOCOL.md). CSVs: [`results/hidden/`](../results/hidden). Full table: [`results/hidden/summary.txt`](../results/hidden/summary.txt). Each cell is SGBM / StereoBM.

### Princeton scenes 3–4: real fog and rain (2,320 pairs)

| Pairs | Raw | Dec 13 | field14 | **MGSR** |
|---|---|---|---|---|
| Clear (40) | 43.87 / 53.25 | 0 edits | 0 edits | **0 edits** |
| One bad camera (1,520) | 73.32 / 86.60 | 72.87 / 86.62 | 73.32 / 86.60 | **66.58 / 80.92** |
| ↳ day (760) | 65.24 / 82.30 | 65.00 / 82.34 | 65.24 / 82.30 | **52.38 / 71.32** |
| ↳ night (760) | 81.39 / 90.90 | 80.74 / 90.90 | 81.39 / 90.90 | **80.78 / 90.52** |
| ↳ fog (1,360) | 72.99 / 86.40 | | 72.99 / 86.40 | **66.45 / 80.74** |
| ↳ rain (160) | 76.11 / 88.29 | | 76.11 / 88.29 | **67.71 / 82.43** |
| Both bad (760) | 69.77 / 82.75 | 69.78 / 82.75 | 69.77 / 82.75 | **69.77 / 82.75** |

MGSR on one-bad pairs:

- 884 of 1,520 pairs edited.
- SGBM: 873 better, 636 tied, 11 worse. All 11 are night pairs. The worst loss is 0.41 points, and StereoBM improved on every one of them.
- StereoBM: 884 better, 0 worse. No pair got worse on both matchers.
- 95% interval of the SGBM gain (whole scenes resampled): +6.42 to +7.05 points. With only 2 scenes this interval is narrow by construction.
- The healthy camera was edited on 3 pairs (scene 3, night, light rain), costing at most 0.02 points. field14 made the same 3 edits.

### Middlebury 2021: cameras at different exposures (344 pairs)

| Group | Raw | Dec 13 | field14 | **MGSR** |
|---|---|---|---|---|
| All | 73.96 / 78.14 | 73.96 / 78.15 | 64.27 / 74.03 | **61.19 / 71.88** |
| Ambient lighting (236) | 71.90 / 73.98 | 71.88 / 73.97 | 59.66 / 69.15 | **57.26 / 67.62** |
| Torch lighting (108) | 78.47 / 87.25 | 78.51 / 87.27 | 74.34 / 84.68 | **69.77 / 81.18** |

- 311 pairs edited. SGBM: 297 better, 13 worse (worst 4.76). StereoBM: 301 better, 10 worse (worst 10.70). No pair got worse on both.
- 95% interval of the SGBM gain (11 physical scenes resampled): +10.3 to +15.7 points.
- The camera at the middle exposure was also edited on 152 pairs. These are constructed pairs, so either camera can be the worse one.

### Middlebury 2021: both cameras at the same setting (355 pairs)

This is the check that a matched pair is left alone.

| | Raw | Dec 13 | field14 | **MGSR** |
|---|---|---|---|---|
| Mean | 57.90 / 68.59 | 57.90 / 68.60 | 57.74 / 68.56 | **57.70 / 68.50** |
| Pairs edited | | 28 | 19 | **21** |
| Worse on SGBM / StereoBM | | 14 / 18 | 7 / 12 | **8 / 12** |
| Worse on either / on both | | | 14 / 5 | **15 / 5** |
| Worst SGBM loss | | 3.30 | 1.52 | **1.52** |

Flash pairs (29) got no edits. Ambient (224): 10 edits, 7 SGBM losses. Torch (102): 11 edits, mean improved 67.35 → 66.63, 1 SGBM loss. Worst case: skates1 L0/e2, +1.52 SGBM.

### Development vs hidden (MGSR, one bad camera, Princeton)

| | Raw | MGSR | Gain | Edited | SGBM worse |
|---|---|---|---|---|---|
| Development (scenes 1–2, shots 0 and 5) | 66.18 | 56.85 | 9.33 | 1,227 of 1,520 | 0 |
| Hidden (scenes 3–4, all 10 shots) | 73.32 | 66.58 | 6.74 | 884 of 1,520 | 11 (≤ 0.41) |

The hidden scenes are harder, especially at night (raw 81.4). At night MGSR edits only 179 of 760 pairs.

## Development results (MGSR)

CSVs: [`results/development/`](../results/development). SGBM Bad2.

| Data and condition | Pairs | Raw | MGSR | Better / tied / worse | Worst loss |
|---|---:|---:|---:|---:|---:|
| DrivingStereo, rainy | 500 | 47.63 | **44.09** | 189 / 308 / 3 | 0.28 |
| DrivingStereo, foggy | 500 | 44.74 | 44.67 | 8 / 492 / 0 | 0 |
| DrivingStereo, sunny and cloudy | 1,000 | 33.03 | 33.01 | 10 / 990 / 0 | 0 |
| Princeton, clear | 40 | 40.76 | 40.76 | 0 / 40 / 0 | 0 |
| Princeton, both bad | 760 | 59.79 | 59.78 | 2 / 757 / 1 | 0.17 |
| Princeton, one bad camera | 1,520 | 66.18 | **56.85** | 1,227 / 293 / 0 | 0 |
| Middlebury 2005/06, different settings | 216 | 65.85 | **46.61** | 154 / 60 / 2 | 3.78 |
| Middlebury 2014, different exposure | 23 | 57.53 | **44.81** | 23 / 0 / 0 | 0 |
| Middlebury 2014, different lighting | 23 | 74.84 | 74.59 | 2 / 21 / 0 | 0 |

- **Clean inputs:** no edits on 243 matched Middlebury 2005/06 settings, 23 original 2014 pairs and 40 clear Princeton pairs. 11 of 1,000 sunny or cloudy driving frames were edited, with no loss for either matcher.
- **Wet lenses (StereoWaterdrop, no true depth):** R1 is the share of valid dry-lens predictions that change by more than 1 px. Captured wet pairs: 47.15 → 44.57 (24 pairs, 0 worse). Wet/dry recombinations: 40.25 → 37.46 (48 pairs, 0 worse).
- **Other matchers, Princeton one bad camera:** StereoBM 79.25 → 72.38. Census (development check only) 76.88 → 75.99, with 34 losses.

### Comparison with simple classical methods (development, same inputs)

Each method is applied to each image on its own. Mean SGBM Bad2, then the number of pairs worse than raw in brackets. The water rows use R1.

| Data | Raw | MGSR | CLAHE | Local standardisation | IPOL 2024 dehazing |
|---|---:|---:|---:|---:|---:|
| Rainy drive | 47.63 | **44.09 (3)** | 49.60 (364) | 45.41 (183) | 44.41 (113) |
| Foggy drive | 44.74 | **44.67 (0)** | 45.44 (304) | 47.92 (377) | 47.01 (434) |
| Princeton, one bad camera | 66.18 | **56.85 (0)** | 64.56 (389) | 59.65 (175) | 67.42 (1,030) |
| Princeton, clear | 40.76 | 40.76 (0) | **38.14 (0)** | 39.34 (10) | 43.07 (40) |
| Princeton, both bad | 59.79 | 59.78 (1) | **58.91 (292)** | 60.57 (399) | 63.78 (753) |
| StereoWaterdrop, captured wet (R1) | 47.15 | **44.57 (0)** | 57.69 (24) | 59.73 (24) | 51.10 (20) |
| StereoWaterdrop, wet/dry (R1) | 40.25 | **37.46 (0)** | 51.84 (48) | 54.15 (48) | 46.66 (42) |

IPOL is our own implementation of Lisani and Hessel (2024), Algorithm 5. We did not run the authors' code. On rainy driving, IPOL had more wins against raw (387 vs 189), and MGSR's mean lead is only 0.32 points.

## Pros and cons

**Pros**

- Large gain when **one camera** is degraded: −6.7 points on hidden Princeton, −12.8 on hidden Middlebury 2021 exposure pairs. It is much better than CLAHE, standardisation and IPOL dehazing on these pairs.
- **Clean pairs are left alone:** 0 of 40 clear hidden Princeton pairs edited; no flash pair edited.
- Helps **both matchers** on one-bad pairs. No hidden Princeton or exposure pair got worse on both SGBM and StereoBM. Five of the 355 matched pairs did.
- No training data, no labels, no tuned per-dataset constants. One entry point for every kind of damage.

**Cons**

- **Little gain at night** (−0.6 on hidden Princeton) and **none when both cameras share the same fog or rain.**
- **Not loss-free on unseen data:** 11 small SGBM losses on Princeton, 13 on Middlebury exposure pairs (worst 4.76), and 15 of 355 matched pairs worse on at least one matcher.
- **The healthy camera is sometimes edited** (3 hidden Princeton pairs; 152 middle-exposure cameras in Middlebury 2021).
- **The gain depends on the matcher.** Large for SGBM, smaller for StereoBM, small for Census.
- **Slow:** several seconds per pair on a CPU.
- **Flare, dirt, noise and blur have no real test with true depth.** Those results are synthetic only.
