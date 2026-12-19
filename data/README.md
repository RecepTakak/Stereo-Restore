# Data

No dataset files are in this repo. They are large, and each dataset has its own licence and citation rules. Download them from the official pages and place them as shown. The eval scripts read `data/` by default; use `--data <folder>` to point elsewhere.

## Princeton Pixel-Accurate Depth Benchmark (real fog and rain)

- **Source:** <https://github.com/gruberto/PixelAccurateDepthBenchmark> (Gruber et al., 3DV 2019). Follow the download instructions there.
- **File:** `pixel_accurate_depth_benchmark.zip`, 26,096,902,005 bytes,
  SHA-256 `79872e0f31f3de78b191b92d26cbb47021d31dd8876ea90f9cba65b0be045d99`.
- **Unpack** only what the evaluation needs (about 1.5 GB per scene):

```powershell
python -I eval/princeton_extract.py list
python -I eval/princeton_extract.py tune      # scenes 1-2
python -I eval/princeton_extract.py hidden    # scenes 3-4
```

```
data/princeton/pixel_accurate_depth_benchmark.zip
data/princeton/extracted/rgb_left_8bit/scene1_day_clear_0.png ...
data/princeton/extracted/rgb_right_8bit/...
data/princeton/extracted/intermetric_rgb_left/scene1.npz ...
```

## Middlebury (real exposure and lighting changes)

Source: <https://vision.middlebury.edu/stereo/data/>. Cite the papers listed on each page.

| Suite | Page | Layout expected by `eval/middlebury.py` |
|---|---|---|
| `m2014` | [scenes2014](https://vision.middlebury.edu/stereo/data/scenes2014/) | `data/middlebury/<Scene>-perfect/{im0.png, im1.png, im1E.png, im1L.png, disp0.pfm, calib.txt}` for the 23 scenes with public truth. |
| `m0506` | [scenes2005](https://vision.middlebury.edu/stereo/data/scenes2005/), [scenes2006](https://vision.middlebury.edu/stereo/data/scenes2006/) | `data/middlebury2005/<Scene>/…` and `data/middlebury2006/<Scene>/…`, full size, with `disp1.png` and `Illum{1,2,3}/Exp{0,1,2}/view{1,5}.png` (any sub-folder depth). 6 + 21 scenes. |
| `m2021`, `cross` | [scenes2021](https://vision.middlebury.edu/stereo/data/scenes2021/) | `data/middlebury2021/<scene>/{disp0.pfm, calib.txt}` and `data/middlebury2021ambient/<scene>/<lighting>/im{0,1}e<k>.png` (lighting folders such as F0, L0, T0). 24 viewpoints. |

The 2014 scene list: Adirondack, Backpack, Bicycle1, Cable, Classroom1, Couch, Flowers, Jadeplant, Mask, Motorcycle, Piano, Pipes, Playroom, Playtable, Recycle, Shelves, Shopvac, Sticks, Storage, Sword1, Sword2, Umbrella, Vintage.

## Other development data (not used by `eval/`)

These were used during development with the frozen code in `provenance/frozen.zip`. Their results are in `results/development/`.

- DrivingStereo weather frames: <https://drivingstereo-dataset.github.io/>
- StereoWaterdrop: see the [IROS 2021 paper](https://cqf.io/papers/Stereo_Waterdrop_Removal_IROS21.pdf)
- RobustSpring / Spring: <https://spring-benchmark.org/>
- ETH3D two-view: <https://www.eth3d.net/datasets>
