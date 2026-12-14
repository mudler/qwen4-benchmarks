"""Read PolyStrata startup counts for the trials in a checked native JSONL file."""
import csv
import json
from pathlib import Path
import re
import sys


def residency(records, directory):
    groups = {(r["device"], r["weights"], r["mode"], r["concurrency"])
              for r in records if r["engine"] == "polystrata"}
    for device, weights, mode, slots in sorted(groups):
        log = directory / f"polystrata-{device}-{weights}-{mode}" / f"p{slots}.log"
        pattern = (r"loaded in ([\d.]+) s; (\d+) of (\d+) routed experts in VRAM"
                   r" \(([\d.]+) GiB\), (\d+) CPU threads")
        (seconds, used, total, gib, threads), = re.findall(pattern, log.read_text())
        if not 0 <= int(used) <= int(total):
            raise ValueError(f"Invalid expert count in {log}")
        yield device, weights, mode, slots, seconds, used, total, gib, threads


if __name__ == "__main__":
    with open(sys.argv[1]) as source:
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow(["device", "weights", "mode", "streams", "load_seconds",
                         "resident_experts", "total_experts", "expert_GiB", "cpu_threads"])
        writer.writerows(residency(map(json.loads, source), Path(sys.argv[2])))
