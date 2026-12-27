# Related work

Published numbers use other datasets, thresholds and masks. **Only results computed on the same inputs, in this repo, support a ranking.** Where we say "adapted", we wrote our own version; we did not run the authors' code unless stated.

## Closest work

| Study | What it does | How it relates to ours |
|---|---|---|
| [Jiao et al., IJCV 2017](https://link.springer.com/article/10.1007/s11263-017-1015-9) | Joint denoising and disparity: stereo structure guides non-local denoising, with a noise-tolerant cost and multiscale iteration. | Closest idea. We return a repaired image pair for an unchanged matcher, and we tested whether a second pass helps (it did not). We ran the released demo on two Motorcycle cases only; no full reproduction. |
| [Doutre & Nasiopoulos, JVRB 2012](https://doi.org/10.20385/1860-2037/9.2012.4) | Pre-processing for a pair with one blurred image: DCT bands of both images get the same energy. | Closest setup: one bad image and an unchanged matcher. Made for blur, without matching points. We implemented it and ran it on the same pairs ([report](../report/README.md)). |
| [Heo, Lee & Lee, CVPR 2007](https://doi.org/10.1109/CVPR.2007.382999); [Alkinani & El-Sakka, ICIAR 2016](https://www.csd.uwo.ca/~melsakka/publications/conferences/pdfs/2016_iciar_monagi.pdf) | Non-local restoration and cross-view patch pooling. | Earlier uses of the other view. We measure the effect on disparity errors against the same filters applied to each view alone. |
| [H. Li et al., Sensors 2023](https://www.mdpi.com/1424-8220/23/17/7372) | Thermal stereo: non-local means, SGBM, weighted least squares. | We adapted the sequence to colour images. It was the strongest external method on 63 noisy pairs (66.40 vs our 62.13 at the time). |
| [Z. Li et al., Electronic Research Archive 2024](https://www.aimspress.com/article/doi/10.3934/era.2024195) | Improved Census cost and adaptive cross-pyramid aggregation. | We adapted its consistency and filling stage, and its cost with four-path SGM. The full aggregator is untested here. |
| [Chen, Shan & Zhang, Applied Sciences 2025](https://www.mdpi.com/2076-3417/15/11/5837) | Modified Census and intensity differences across scales for weak texture. | Solves ambiguity inside the matcher, not in the images. Not reproduced. |
| [Zhu, Tan & Li, Scientific Reports 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11039479/) | Cauchy proximal splitting before matching; mismatch 29.22 → 26.62 on four degraded Middlebury 2021 pairs (from their table). | Supports restoring before matching. Different damage and error definitions; not run. |
| [Wang et al., ICIP 2026](https://arxiv.org/abs/2606.00379) | Classical low-light stereo with boundary-aware SGM. Main Middlebury result scores about 2.8 % of pixels, accepting the closest truth in a 19×19 window. | Sparse, lenient scoring. Our Bad2 charges every missing pixel at its exact location. Not comparable numerically. |
| [Lisani & Hessel, IPOL 2024](https://doi.org/10.5201/ipol.2024.530) | Classical dehazing (Algorithm 5). | We implemented it and ran it as a control on the same inputs (see [RESULTS.md](RESULTS.md)). |

## Datasets

| Dataset | Use here |
|---|---|
| [Princeton Pixel-Accurate Depth Benchmark](https://github.com/gruberto/PixelAccurateDepthBenchmark) (Gruber et al., 3DV 2019) | Real fog and rain with dense true depth. Scenes 1–2 tuning, 3–4 hidden. |
| [Middlebury 2005](https://vision.middlebury.edu/stereo/data/scenes2005/), [2006](https://vision.middlebury.edu/stereo/data/scenes2006/), [2014](https://vision.middlebury.edu/stereo/data/scenes2014/), [2021](https://vision.middlebury.edu/stereo/data/scenes2021/) | Real exposure and lighting changes with true depth. 2021 hidden. |
| [DrivingStereo](https://drivingstereo-dataset.github.io/) | Real rainy, foggy, sunny and cloudy road frames. |
| [StereoWaterdrop](https://cqf.io/papers/Stereo_Waterdrop_Removal_IROS21.pdf) | Real wet lenses; no true depth (R1 only). |
| RobustSpring, Spring, ETH3D | Development: corruptions and synthetic damage. |

## What we can claim

- Borrowing detail from the healthy camera lowers SGBM and StereoBM errors on real one-bad pairs, on unseen scenes, compared with leaving the pair alone. On development scenes it also beats the simple per-image methods we ran (CLAHE, local standardisation, IPOL dehazing).
- We cannot rank against published scores from other papers.
