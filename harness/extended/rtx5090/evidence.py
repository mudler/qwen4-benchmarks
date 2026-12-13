"""Extract measured kernel times, correctness counts and launch evidence."""

import csv
import json
import re
import sys
from pathlib import Path

out = Path(sys.argv[1])
with (out / "kernels.csv").open("w") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["keys", "tokens", "iteration", "switch", "us_per_run"])
    for path in sorted(Path(".").glob("li-?-?.log")):
        for line in path.read_text().splitlines():
            m = re.search(r"kv=(\d+),nb=(\d+),.* -\s+([0-9.]+) us/run", line)
            if m:
                k, n, t = m.groups()
                w.writerow([k, n, path.name[3], path.name[5], t])
with (out / "checks.jsonl").open("w") as f:
    for name in ["HC_NORM_MIX", "HC_NORM_MIX_EXACT", "index", "li"]:
        for switch in [0, 1]:
            text = Path(f"{name}-{switch}.log").read_text()
            passed, total = map(
                int, re.search(r"(\d+)/(\d+) tests passed", text).groups()
            )
            traces = [
                l
                for l in text.splitlines()
                if l.startswith("TRACE ")
                and ("lightning_indexer_kernel_" in l or "localai_hc_norm" in l)
            ]
            print(
                json.dumps(
                    {
                        "test": name,
                        "switch": switch,
                        "passed": passed,
                        "total": total,
                        "traces": traces,
                    }
                ),
                file=f,
            )
