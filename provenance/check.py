"""Check that this repo holds the frozen MGSR plug-in (field15b) and the recorded results.

    python provenance/check.py

1. methods/*.py and requirements.txt have the hashes in provenance/freeze.json.
2. provenance/frozen.zip holds exactly the files and hashes in freeze.json.
3. Every file listed in a results/*/SHA256SUMS has that hash.
4. The hidden CSVs match provenance/hidden-run/RESULTS.sha256, written right after the hidden run.
"""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sums(path):
    return {name: h for h, name in (line.split("  ", 1) for line in path.read_text().splitlines() if line.strip())}


def main():
    freeze = json.loads((ROOT / "provenance/freeze.json").read_text())
    failures = []
    plugin = [f"methods/{n}.py" for n in ("artifacts", "core", "cross_view", "optics", "sensor")] + ["requirements.txt"]
    for rel in plugin:
        if sha((ROOT / rel).read_bytes()) != freeze["files"][rel]:
            failures.append(rel)
    print(f"plug-in files vs freeze.json: {len(plugin) - len(failures)} of {len(plugin)} match")

    with zipfile.ZipFile(ROOT / "provenance/frozen.zip") as z:
        bad = [n for n in z.namelist() if freeze["files"].get(n) != sha(z.read(n))]
        if set(z.namelist()) != set(freeze["files"]) or bad:
            failures.append("frozen.zip")
        print(f"frozen.zip vs freeze.json: {len(z.namelist()) - len(bad)} of {len(freeze['files'])} match")

    for listing in sorted((ROOT / "results").glob("*/SHA256SUMS")):
        expected = sums(listing)
        bad = [n for n, h in expected.items() if sha((listing.parent / n).read_bytes()) != h]
        failures += [f"{listing.parent.name}/{n}" for n in bad]
        print(f"results/{listing.parent.name}: {len(expected) - len(bad)} of {len(expected)} match SHA256SUMS")

    recorded = sums(ROOT / "provenance/hidden-run/RESULTS.sha256")
    bad = [n for n, h in recorded.items() if sha((ROOT / "results/hidden" / n).read_bytes()) != h]
    failures += [f"hidden/{n}" for n in bad]
    print(f"hidden CSVs vs RESULTS.sha256: {len(recorded) - len(bad)} of {len(recorded)} match")

    if failures:
        sys.exit("MISMATCH: " + ", ".join(failures))
    print("All checks passed.")


if __name__ == "__main__":
    main()
