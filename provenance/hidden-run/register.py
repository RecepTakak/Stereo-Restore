"""Register the single hidden evaluation before any hidden image is opened. Run from the project root.

Records the three frozen plug-ins (Dec 13, field14, field15b), the evaluation code, the data split,
library versions and the start time in results/work/hidden/REGISTRATION.json. Refuses to overwrite.
"""
import hashlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

OUT = Path("results/work/hidden/REGISTRATION.json")
PLUGINS = {"dec13": ("results/work/field/dec13", "results/unified/freeze.json"),
           "field14": ("results/work/field14", "results/work/field/freeze/freeze.json"),
           "field15b": ("results/work/field15b", "results/work/field/freeze15b/freeze.json")}
CODE = ["results/work/field/capture_eval.py", "results/work/princeton/princeton_eval.py",
        "results/work/princeton/extract.py", "results/work/princeton/split.json",
        "results/work/field/PROTOCOL.md", "results/work/hidden/run_hidden.ps1"]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


if __name__ == "__main__":
    if OUT.exists():
        raise SystemExit(f"Already registered: {OUT}")
    plugins = {}
    for name, (folder, record) in PLUGINS.items():
        frozen = json.loads(Path(record).read_text())["files"]
        files = {str(p.relative_to(folder)).replace("\\", "/"): sha(p)
                 for p in sorted(Path(folder).glob("methods/*.py")) + [Path(folder) / "weather_eval.py",
                                                                        Path(folder) / "weather_cases.py"]
                 if p.exists()}
        for key, value in files.items():
            if key in frozen and frozen[key] != value:
                raise SystemExit(f"{name}: {key} differs from {record}")
        assert all(k in files for k in frozen if k.startswith("methods/")), name
        plugins[name] = dict(folder=folder, freeze_record=record, freeze_record_sha256=sha(record), files=files)
    data = dict(
        purpose="Single hidden evaluation: Middlebury 2021 (m2021 matched settings, cross exposure pairs) and "
                "Princeton scenes 3-4 (all 10 shots). Approved by the user on 15 Dec 2026 after the field15b freeze.",
        registered_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        python=platform.python_version(), numpy=np.__version__, opencv=cv2.__version__,
        plugins=plugins, code={p: sha(p) for p in CODE},
        princeton_zip_sha256=Path("data/princeton/pixel_accurate_depth_benchmark.zip.sha256").read_text().split()[0],
        not_run="PROTOCOL secondary test (48 synthetic conditions on the 24 default 2021 pairs): no frozen code implements it.")
    OUT.write_text(json.dumps(data, indent=2))
    print("registered", OUT)
