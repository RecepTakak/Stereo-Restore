# Provenance

Records that tie this repo to the frozen version and to the hidden test. Do not edit these files.

| File | What it is |
|---|---|
| `freeze.json` | The MGSR (field15b) freeze record (15 Dec 2026): hashes of 32 source and evaluation files, 67 evidence files, the data split and the selection rule. |
| `frozen.zip` | The exact 32 files listed in `freeze.json`, in the old project layout. It needs the old project around it to run. |
| `hidden-run/` | The registration, run and summary scripts of the hidden test, and `RESULTS.sha256` written right after the run. |

Check that the plug-in in this repo is the frozen one:

```powershell
python provenance/check.py
```
