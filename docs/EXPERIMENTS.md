# What we tried, kept and dropped

This is the record for the report: each idea, what we measured, and the decision. Numbers are SGBM Bad2 (%, lower is better) unless noted. **All of these are development results.** Compare numbers only within one row or table; scenes, scale and noise changed between experiments.

Dates are 2026. Versions are named by date (Dec 13) or by field number (field10 … field15b).

## Summary

| # | Idea | Result | Decision |
|---|---|---|---|
| 1 | Iterate: match, repair, match again | First test: 39.96 raw → 40.21 after 4 passes (21 cases). Later: 2nd pass 62.55 vs 1 pass 62.13. | **Dropped** iteration. One pass. |
| 2 | Fuse our guide disparity with SGBM's | Fusion 57.96 with image transfer, **57.80 without**. | **Dropped** from the plug-in. It hid where the gain came from. |
| 3 | Transfer detail from the other camera | 68.42 (each camera filtered alone) → **62.13** with transfer, 57 of 63 better. | **Kept.** The core idea. |
| 4 | Give the plug-in the noise level | Supplied 62.13 vs estimated 62.12. | **Dropped.** Noise is estimated. |
| 5 | Block-DCT or Wiener filter instead of bilateral | DCT: SGBM 52.48 → 52.27, StereoBM 58.63 → 59.69. Wiener similar. | **Dropped.** Kept the bilateral filter. |
| 6 | One branch per damage type | A noisy and blurred photo got only the noise branch. | **Replaced** by one fixed sequence (Dec 13). Up to 34 points better on mixed damage. |
| 7 | Haze step (Dec 13) | 13 of 14 brightened RobustSpring frames worse. Removing it lost the whole rainy-driving gain. | **Replaced** step by step (field10–14). |
| 8 | Blend in Lab or YCrCb instead of BGR | Lab: noise 62.45 → 62.46, blur 69.55 → 68.83. YCrCb: SGBM better, StereoBM worse. Brightness-only: worse on 168 of 169. | **Not adopted.** Kept BGR; no colour-space blends. |
| 9 | Relative noise test for speckle | RobustSpring speckle R1 51.09 → 25.01; fires on no other image we hold. | **Kept.** |
| 10 | Gentler deblurring (0.03 instead of 0.01) | RobustSpring defocus better; development blur 39.02 → 39.42, defocus 37.74 → 38.12. | **Rejected.** |
| 11 | Always match the two cameras' brightness | Exposure pairs 67.51 → 43.15, but 50 of 54 healthy pairs worse. | **Not adopted as is.** Led to the verified curve (#13). |
| 12 | Depth-correlation cutoff for fog | Fog and brightness ranges overlapped. | **Rejected.** Any cutoff would be picked after seeing the data. |
| 13 | Verified brightness curve and spatial correction (field12–14) | Exposure: 69.06 → 37.07 (54 older pairs), 57.53 → 44.81 (23 newer). | **Kept.** |
| 14 | Local contrast correction per patch (field15a) | Princeton one bad camera 66.18 → 57.14. | **Replaced** by field15b. |
| 15 | Brightness-normalised edges choose the camera (field15b) | 56.85 Princeton, 44.09 rainy driving (field15a: 57.14, 44.87). Cost 1.74 points on 108 older lighting+exposure pairs. | **Kept** (final, named MGSR). |
| 16 | One smooth model for all brightness differences | 2014 lighting 74.59 → 69.97, but edited the clean Shopvac pair (+3.00 SGBM). StereoBM losses 38 → 95. | **Rejected** to keep clean inputs untouched. |
| 17 | Drop parts of the acceptance test | See ablations below. | **Kept** the test as is. |

## Details

### 1. Iteration (2 Dec)

The first restorer ran SGBM both ways and blended 75 % of the aligned donor colour where neighbours agreed. Repeating helped on one noisy Motorcycle pair (41.17 → 38.31 after 4 passes), but it also broke 78,897 correct estimates. On 21 mixed cases, plain SGBM won: 39.96 vs 40.21. Noise was the only condition where the loop helped (5 of 6).

Later, on 63 noisy pairs, a second pass made the mean worse (62.13 → 62.55).

### 2. Disparity fusion (12 Dec)

Our patch guide already estimates disparity. Fusing it with SGBM gave the best score of the time. But fusion **without** image transfer was as good (57.80 vs 57.96). So fusion alone could not show that the other camera's detail helps. We moved fusion out of the plug-in. The plug-in returns images only, and the final matcher is unchanged.

### 3. Does the other camera earn its place?

Same noise estimate, same bilateral filter, same SGBM. Only cross-view transfer is switched on or off (169 noisy Middlebury pairs, Dec 12 version):

| Matcher | Raw | Each camera filtered alone | With transfer | Transfer better |
|---|---:|---:|---:|---:|
| SGBM | 74.71 | 71.00 | **62.88** | 168 of 169 |
| StereoBM | 88.30 | 83.37 | **67.99** | 169 of 169 |

### 5. Memory budget bug (12 Dec)

A fix for Shopvac's brightness difference worked in a diagnostic run but not in the plug-in. The plug-in halved the guide resolution on large images. Raising the guide budget to 1 GiB fixed it.

### 7. The haze step (13–14 Dec)

On RobustSpring the Dec 13 haze step took brightened frames for fog. Removing it, or keeping it only when the veil grows with distance, fixed those frames but lost the 186 rainy-driving corrections. Later versions replaced it:

- **field10:** noise is measured only after the gain between the views is removed.
- **field11:** the brightness change is smoothed; fine texture is kept.
- **field12:** the contrast change is anchored to the dark level; clipped highlights are checked; both views must agree that the change helps.
- **field13:** that agreement must beat the remaining variation by a margin. A separate colour test was removed.
- **field14:** the donor region must also have support, not only the recipient.

### 15–16. Choosing field15b (15 Dec)

field14 did almost nothing on Princeton one-bad pairs. A far object in fog loses nearly all its contrast while a near one looks normal, and one curve cannot fit both. field15a added a per-patch contrast and colour correction. Some dark cameras looked more detailed than they were, so field15b chooses the camera by brightness-normalised edges.

A single smooth model in place of both brightness estimates (#16) was the last simplification we tried. It edited a clean pair and raised StereoBM losses, so we kept two estimates with one shared acceptance test.

### 17. Ablations of the final version

377 development trials, 11 configurations ([`results/development/ablation.csv`](../results/development/ablation.csv)). On 152 one-bad Princeton trials (shot 0), the full version gained 9.59 points with no losses.

| Removed | Effect |
|---|---|
| Local calibration (spatial correction) | Gain erased |
| Patch alignment | 3.05 points, 21 losses |
| Local gain | 4.63 points, 3 losses |
| Whole-image curve | 2014 exposure gain 12.72 → 0.42 |
| Relative detail check | 3 of 4 dry StereoWaterdrop controls harmed |
| One-code floor | Mean almost unchanged, but it admits one night-rain case with a 1.04-point loss |
| Reverse check, or a one-code-only test | Almost no change in the mean |

### Other checks

- **Controls:** CLAHE, local standardisation and IPOL dehazing, applied to each image alone. See [RESULTS.md](RESULTS.md).
- **Was the gain just fewer holes?** Partly. On Princeton one-bad pairs, valid estimates rose from 61.42 % to 72.35 % of labelled pixels. On pixels where both runs gave an answer, Bad2 still fell (44.19 → 39.91, 152 pairs, 0 worse), and the mean error fell (9.09 → 5.58 px).
- **Simulation vs real rain:** on the same 40 Princeton pairs, simulated streaks gave a 19.79-point gain; recorded rain gave 10.14 and 11.78. Simulated severities are not calibrated to real ones.

## Sources in the old project folder

The full history is in the old project folder (not in this repo): `JOURNEY.md`, `STUDY.md`, `PAPER.md`, `FIELD15B.md`, and the reports `BBL558E-*.md`.
