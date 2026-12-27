# Results

One CSV row per stereo pair. Each folder has a `SHA256SUMS` file.

## `hidden/`: the one-time hidden test (15 Dec 2026)

`<suite>_<version>.csv` for suites `princeton` (scenes 3–4), `m2021` (matched settings) and `cross` (exposure differences), and versions `dec13`, `field14` and `field15b` (the final MGSR). All three versions were scored on the same pairs in the same run. `summary.txt` is the full table. `REGISTRATION.json` holds the code hashes recorded before any hidden file was opened.

```powershell
python eval/summarize.py princeton results/hidden/princeton_dec13.csv results/hidden/princeton_field14.csv results/hidden/princeton_field15b.csv
```

## `development/`: MGSR on development data

| File | Data |
|---|---|
| `princeton.csv` | Princeton scenes 1–2, shots 0 and 5 |
| `m0506.csv`, `m2014.csv` | Middlebury 2005/06 and 2014 |
| `driving.csv` | DrivingStereo weather frames |
| `water.csv` | StereoWaterdrop (R1) |
| `robust.csv` | RobustSpring (R1) |
| `spring.csv`, `eth3d.csv`, `dev.csv`, `mixed.csv`, `gates.csv`, `controls.csv`, `ethclean.csv` | Synthetic damage and clean controls |
| `princeton_controls*.csv`, `princeton_ipol.csv`, `driving_controls.csv`, `water_controls.csv` | CLAHE, local standardisation and IPOL dehazing on the same inputs |
| `princeton_census_field15.csv`, `census_m0506.csv`, `census_m2014.csv` | Census matcher (development check only) |
| `ablation.csv` | Parts of the plug-in switched off |
| `gate_audit.csv` | Why MGSR passed up some field15a edits |
| `real_summary.csv` | Summary of the real-data suites |

All files match the evidence hashes in the freeze record, except `real_summary.csv`, `gate_audit.csv`, `driving_controls.csv` and `water_controls.csv`, which were made after the freeze.

## Main columns

| Column | Meaning |
|---|---|
| `scene`, `frame`, `kind`, `level`, `views` | Which pair. `views` is the damaged side (`left`, `right`, `both`, `none`). |
| `changed_left`, `changed_right` | Whether the plug-in changed that image. |
| `edited` | Number of changed pixels over both images. |
| `filter_s` | Plug-in time in seconds. |
| `raw_sgbm_bad2`, `auto_sgbm_bad2` | SGBM Bad2 before and after. Same for `bm` (StereoBM). |
| `*_bad1`, `*_coverage`, `*_mae`, `*_pixels` | 1-px error rate, share with an estimate, mean absolute error, scored pixels. |

Some development files have extra columns (for example synthetic damage masks or R1).
