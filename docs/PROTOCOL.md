# Evaluation protocol

## Metric

- **Bad2:** the percentage of pixels with finite true disparity where the estimate is missing or differs by more than 2 **original** pixels. Missing estimates count as errors.
- **Matchers:** OpenCV StereoSGBM (colour, block 5, P1 = 8·3·25, P2 = 32·3·25) and StereoBM (grey, block 15), with the same disparity range. SGBM is primary. The settings never change between raw and restored pairs ([`eval/common.py`](../eval/common.py)).
- **Paired comparison:** each pair is scored raw and after the plug-in. Report means, the change in points (raw − restored), better / tied / worse counts, the worst loss, and edits to the healthy camera.
- **Failure rule:** an edit to a clean image or a healthy camera counts as a failure only if it makes a matcher worse.
- **Intervals:** 95 % bootstrap of the mean SGBM gain, resampling whole physical scenes 10,000 times with seed 19631. Middlebury 2021 viewpoints of one scene (artroom1, artroom2) form one physical scene.
- **No pooling** across datasets.
- **R1** (StereoWaterdrop, RobustSpring, no true depth): the share of valid raw clean predictions that become missing or move by more than 1 px. It measures consistency, not accuracy.

## Data split rule (set 14 Dec 2026, before any new data was opened)

- Split every real dataset **by physical scene**, about 70/30, with at least 2 scenes hidden.
- Hidden scenes are **drawn at random** with seed 19631 and recorded before any image is opened.
- Everything that informed development stays on the tuning side: the synthetic suites, Middlebury 2005/06 and 2014, DrivingStereo, RobustSpring, StereoWaterdrop and ETH3D.
- **Hidden parts:** Middlebury 2021 (all 24 viewpoints, 11 physical scenes) and Princeton scenes 3 and 4 ([`eval/split.json`](../eval/split.json)).
- Each hidden part is evaluated **once**, after a freeze.
- We cannot capture our own images. Flare, smudges, dirt, noise and blur therefore have no real test with true depth. Those results stay labelled as synthetic.

## Princeton Pixel-Accurate Depth Benchmark

- 4 static scenes, each by day and by night: clear, fog at 17 visibilities (20–100 m), rain at 15 and 55 mm/h. 10 shots per setting.
- Truth: the benchmark's dense depth (`intermetric_rgb_left`), converted to disparity as 0.202993 m × 2355.722801 px / depth, inside the benchmark crop (top 270, right 20, bottom 20, left 170 px).
- Inputs are area-resampled to half size. Disparity range 64 at half size for every scene, set on the tuning scenes only (99.9th percentile of true disparity 40.6 px).
- Conditions per scene, daytime and shot:
  - **clear:** the captured clear pair;
  - **both bad (captured):** both cameras in the same weather;
  - **one bad:** a clear image on one side and the same-index weather image on the other, each side in turn. The rig and scene are static, and there is one depth map per scene.
- Development used shots 0 and 5 of scenes 1–2. The hidden test used all 10 shots of scenes 3–4.

## Middlebury 2021 (hidden)

- **m2021, matched settings:** every lighting folder and exposure, with both cameras at the same setting. This checks that matched pairs are left alone.
- **cross, exposure differences:** in each lighting folder, the lower-middle exposure on one camera against the darkest or brightest on the other, each camera in turn. These are constructed pairs of real photographs, not simultaneous captures.
- Quarter size, area resampling, nearest-exact truth, calibrated disparity range scaled by 1/4. Scored in original pixels.

## How the hidden test was run (15 Dec 2026)

1. MGSR (version field15b) was frozen. The freeze record holds 32 file hashes and 67 evidence hashes ([`provenance/freeze.json`](../provenance/freeze.json)).
2. Before any hidden file was opened, a registration file recorded the hashes of all three plug-ins (Dec 13, field14 and field15b = MGSR), checked against their freeze records, plus the evaluation code ([`results/hidden/REGISTRATION.json`](../results/hidden/REGISTRATION.json)).
3. Princeton scenes 3–4 were unpacked and scored. Middlebury 2021 was scored as m2021 and cross. All three versions were scored in the same run.
4. Dec 13 crashed on two runs. Its own code raised a numerical warning (`_fill`, invalid value in multiply), and the strict `-W error` setting made it fatal. Dec 13 was rerun with warnings logged. The rerun reproduced all 1,162 rows written before the crash, with 0 differences. field14 and MGSR raised no warning.
5. Result checksums were written right after the run ([`provenance/hidden-run/RESULTS.sha256`](../provenance/hidden-run/RESULTS.sha256)). Nothing was tuned or rerun after any result was read.
6. **Not run:** the planned secondary test (48 synthetic damage types on the 24 default 2021 pairs). No frozen code implemented it.

The scripts used for that run are in [`provenance/hidden-run/`](../provenance/hidden-run). They ran in the old project layout, so their paths do not match this repo.

## After the hidden test

The hidden data is now spent. Any new version tuned after 15 Dec 2026 has **no untouched test** on these datasets. A new claim needs a new hidden set, drawn the same way before it is opened.

## Reproducing with this repo

The scripts in [`eval/`](../eval) are a clean rewrite of the frozen evaluation code. They were checked against the recorded MGSR results on development data:

| Check | Rows | Differences |
|---|---:|---:|
| Princeton scenes 1–2, shot 0, 6 settings | 64 | 0 |
| Middlebury 2014, all 23 scenes | 69 | 0 |
| Middlebury 2005/06, Art and Aloe | 34 | 0 |
| Middlebury 2021 pair list (file names only, no images read) | 355 + 344 | 0 |
| `eval/summarize.py` on the hidden CSVs vs the recorded summary | 84 table rows | 0 |

Every compared cell (changed flags, edited pixels, Bad2, Bad1, coverage, MAE, pixel counts for both matchers, raw and restored) was identical. The other development suites (DrivingStereo, RobustSpring, StereoWaterdrop, ETH3D, Spring, synthetic) were run with the frozen code in [`provenance/frozen.zip`](../provenance/frozen.zip). That archive needs the old project around it to run.
