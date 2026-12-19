# Examples (SGBM, MGSR)

Each folder has three images:

- `disparity_raw.png`: SGBM on the unedited pair.
- `disparity_field15b.png`: the same SGBM after the plug-in. Both previews use the same scale. Black means no estimate.
- `error_map.png`: per-pixel change. **Blue** = newly correct, **orange** = newly wrong, **light grey** = correct both times, **dark grey** = wrong or missing both times, **near black** = no true depth. Correct means within 2 original pixels.

The input photos are not included. They belong to the datasets (see [data/README.md](../data/README.md)). To remake an example, download the pair and run `run.py` (see the main README).

| Folder | Pair | SGBM Bad2 | Note |
|---|---|---|---|
| [`rain_median`](rain_median) | DrivingStereo rainy, frame 2018-08-17-10-16-43-427, range 128 | 35.87 → 30.98 | The median gain among the 189 improved frames. |
| [`rain_loss`](rain_loss) | DrivingStereo rainy, frame 2018-08-17-10-17-06-136, range 128 | 44.54 → 44.82 | The largest loss among the 500 rainy frames. |
| [`fog`](fog) | Princeton scene 1, day, shot 0: left from 35 m fog, right clear; range 64 | 83.05 → 57.82 | Chosen to show a strong correction. The right image stayed identical. |
| [`sun`](sun) | Princeton scene 1, day, shot 0: the clear pair; range 64 | 29.57 → 29.57 | Both images returned unchanged. |

All four are development data (Princeton scene 1 and DrivingStereo were used during design).
