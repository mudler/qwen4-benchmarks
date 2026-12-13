"""Export each separately loaded arm of the one-slot CUDA switch tests."""

import json
import subprocess
import sys
from pathlib import Path

for path in sorted(Path("runs").glob("switch-*")):
    output = subprocess.check_output(
        [sys.executable, str(Path(__file__).with_name("export.py")), str(path)],
        text=True,
    )
    for line in output.splitlines():
        row = json.loads(line)
        row["mode"] = path.name
        print(json.dumps(row))
