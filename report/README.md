# Final report

> **Draft. This report needs human review before it is handed in.**

- `MGSR_Report.pdf`: the report as a PDF. `MGSR_Report.docx` is the same text for editing.
- `report_tests.py`: the extra tests that we ran for the report. They use development data only.
- `results/`: the scores of these tests, one row per image pair.

| File | Report |
|---|---|
| `check.csv` | Table 5: MGSR with and without the check |
| `noise_blur.csv` | Table 6 and Figure 6: added noise and blur |
| `filters.csv` | Table 7 and Figure 6: published filters on the same pairs |
| `second_pass.csv` | Section 4.4: a second pass |
| `small_road.csv` | Section 4.2: healthy road pairs, 384 pixels wide |
| `sharpness_eth3d.csv` | Table 10: a published method (Doutre and Nasiopoulos, 2012) on the 594 ETH3D pairs. `sharpness_match.py` is our code of it. |
| `sharpness_other.csv` | Table 9: the same method on blur, exposure, fog and rain pairs |
| `real_methods.csv` | Table 9: other methods on real fog, rain and exposure pairs. `other_methods.py` is our code of them. |
| `article_setup.csv` | Section 4.2: the blur and noise of the 2012 article, on seven scenes |
| `brightness.csv` | Slides: the motorcycle example |

```powershell
.venv\Scripts\python report/report_tests.py noise_blur out/noise_blur.csv
```

All other tables come from `results/` and `fatih_deneyleri/`.
