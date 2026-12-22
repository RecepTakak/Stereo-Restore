# How the plug-in works

The method is **MGSR** (Match-Gated Stereo Restoration). Its frozen version is **field15b**, frozen on 15 December 2026. Record and result file names keep the `field15b` tag. Its five source files are in [`methods/`](../methods). Their SHA-256 hashes are in [`provenance/freeze.json`](../provenance/freeze.json).

## The short version

A stereo camera has two eyes. A matcher (SGBM) finds the same point in both images. From the shift between them it computes depth. If one image is foggy, wet or badly exposed, the matcher fails there.

The plug-in sits **before** the matcher. It does not compute depth itself. It does this:

1. **Find which pixels match.** It makes a rough match between the two images. It keeps only matches that agree in both directions (left to right and right to left).
2. **Use the good camera as the reference.** Where one image has lost contrast or detail, it adjusts that image toward its partner. It uses the matched points to decide how much.
3. **Keep a patch repair only if it helps.** A patch repair corrects contrast, brightness and colour from matched patches. The plug-in checks it on the matches in the reverse direction. If the two images do not agree better by a clear margin, it throws the repair away. The other repairs have their own evidence tests (see below).

When no step finds evidence of damage, both images come back byte for byte the same. A few healthy pairs are still edited: 21 of 355 in the hidden Middlebury 2021 test. There is no deep learning, no training, no weather classifier, and no input that tells the plug-in what is wrong.

## Interface

```python
from methods import auto_restore
left2, right2 = auto_restore(left, right, {"ndisp": 64})
```

- **Inputs:** two rectified 8-bit BGR images of the same size, and the disparity search range in pixels at that size.
- **Output:** two 8-bit BGR images. An image that needs no change is returned as the same array object.
- **The matcher is not part of the plug-in.** Give the output to any matcher. All results here use OpenCV SGBM and StereoBM with fixed settings (see [`eval/common.py`](../eval/common.py)).

## The steps in order

All steps run on every pair, in this order. Each step returns its input unchanged when it finds no evidence. That way the steps can combine, and a clean pair passes through untouched. Entry point: `stages()` in [`methods/cross_view.py`](../methods/cross_view.py).

### 1. One camera at a time

| Step | Function | What it does |
|---|---|---|
| Clipped samples | `sensor.interpolate_clipped` | Fills samples stuck at 0 or 255 from their neighbours. |
| Blur | `optics.estimate_blur`, `optics.deblur` | Estimates a blur width per camera. Deblurs only when a width is found. |
| Noise | `sensor.estimate_noise`, `sensor.independent_noise` | Estimates noise from quiet tiles. Keeps only noise that the two views do not share. A second test on noise relative to brightness catches speckle. |
| Veil | `sensor.biased_axis`, `sensor.lower_envelope` | Finds a lifted dark level (a veil of light) and removes it. |
| Smoothing | `sensor.bilateral` | Edge-preserving filter, with strength set by the noise estimate. |

If no step finds anything and the images have no unsaturated samples, the plug-in stops here.

### 2. Rough matches (guides)

`patch_guides` compares small grey patches along each image row. It builds one cost volume and runs a semi-global selection in both directions. Where the two directions agree, it averages them. The result is one disparity guide per camera. Large inputs are reduced so the two cost arrays stay under 1 GiB.

### 3. Borrow detail from the other camera

`restore_pair` aligns the other view to each camera with the guide. It then moves each pixel toward the aligned pixel. The weight is high where:

- the match agrees in both directions;
- the camera's own noise is large compared with the difference between the views.

The weight is capped at 0.88. Clipped detail comes back only where both views support it.

### 4. Final corrections on a common grid

`repair_local` in [`methods/artifacts.py`](../methods/artifacts.py) works on a reduced analysis grid, then applies the corrections at full size.

1. **Whole-image brightness curve** (`_balance`). Runs only if neither camera was changed so far. From the matched pixels it builds one monotone curve per colour channel. The curve maps the camera with less contrast onto its partner.
2. **Smooth spatial correction** (`_spatial_balance`). Runs if the curve fails its check. It compares brightness-normalised edges in matched neighbourhoods. The camera with less detail gets a smooth gain and offset that vary across the image. A far object in fog can lose all its contrast while a near one looks normal, and one curve cannot fit both.
3. **Shared veil** (`_shared_gain`). Removes light that varies across the image only if it explains the disagreement in both views, and only if both views have a lifted dark level without many clipped highlights.
4. **One-sided excess light** (`_light_field`). Glare or flare in one camera. Both directions must blame the same camera before anything is subtracted.
5. **Missing detail** (`_transfer`). Small dark spots or droplets. It fills them from the partner only where the geometry around the spot is supported, and only if the donor pixels are not already matched to another surface.

### The acceptance test

The curve (step 4.1) and the spatial correction (step 4.2) share one test, `_improves`:

```
median gain in reverse-match error  >  max(1 code value, residual variation / sqrt(patches))
```

- **Reverse match:** the correction is fitted using the matches from one camera. It is then checked using the matches from the other camera.
- **Residual variation:** what is left after correction. With many independent patches the margin shrinks as 1/sqrt(n).
- **One code value:** a one-level change can come from rounding alone, so it never counts.

## What it is not

- **Not a depth method.** It never passes its own disparity to the matcher. Earlier versions tried disparity fusion. It scored well, but it hid where the gain came from (see [EXPERIMENTS.md](EXPERIMENTS.md)).
- **Not rule-free.** Filter sizes, patch counts and thresholds are design choices. There are no per-dataset or per-weather settings.
- **Not fast.** It is a CPU research prototype: about 4 s per half-size Princeton pair and 5 s per driving pair, measured during concurrent runs.
