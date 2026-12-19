# Open questions

Good next tests and analyses. The hidden data is spent, so new results on Princeton and Middlebury 2021 are **analysis**, not new test evidence. Do not tune on them and then call the result a test.

1. **Night.** Hidden Princeton gain is −12.9 by day but only −0.6 at night, and all 11 SGBM losses are at night. Why? Look at the edited and unedited night pairs (`results/hidden/princeton_field15b.csv`, `frame` starts with `night/`). Is it noise, low contrast, or few valid matches?
2. **Both cameras bad.** With the same fog or rain on both cameras, the plug-in does nothing (3 edits of 760). Is there any shared-weather case where a correction would help SGBM without a clean reference?
3. **Matched-setting edits.** 21 of 355 Middlebury 2021 matched pairs were edited and 15 got worse on at least one matcher (worst: skates1 L0/e2, +1.52). What triggered each edit? Do these pairs contain blur or saturation that justifies a change?
4. **Matcher dependence.** The gain is large for SGBM, smaller for StereoBM and small for Census. Try other classical matchers (for example SGBM in 3-way mode, or a census-based SGM) on the same pairs.
5. **Healthy-camera edits.** 3 hidden Princeton pairs (scene 3, night, light rain) and 152 middle-exposure Middlebury cameras were edited. When is that harmful?
6. **Speed.** About 4–5 s per pair on a CPU. Which steps take the time (`filter_s` column)?
7. **New hidden data.** Any new version needs a fresh hidden set, drawn by scene with seed 19631 before opening (see [PROTOCOL.md](PROTOCOL.md)).
