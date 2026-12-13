"""Export each separately loaded arm of the one-slot CUDA switch tests."""

import json
import subprocess
import sys
from pathlib import Path

paths = (
    map(Path, sys.argv[1:]) if sys.argv[1:] else sorted(Path("runs").glob("switch-*"))
)
for path in paths:
    output = subprocess.check_output(
        [sys.executable, str(Path(__file__).with_name("export.py")), str(path)],
        text=True,
    )
    for line in output.splitlines():
        row = json.loads(line)
        row["mode"] = path.name
        print(json.dumps(row))
