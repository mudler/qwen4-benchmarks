"""Estimate guest CPU steal per burst from periodic Linux /proc/stat samples."""

import csv
import json
import sys
from pathlib import Path


def samples(path):
    lines = path.read_text().splitlines()
    for time, counters in zip(lines[::2], lines[1::2]):
        yield float(time), [int(k) for k in counters.split()[1:9]]


stats = sorted(pair for path in Path(".").glob("*-cpu.log") for pair in samples(path))
writer = csv.writer(sys.stdout, lineterminator="\n")
writer.writerow(
    ["run", "pp", "slots", "rep", "duration_s", "sample_seconds", "steal_pct"]
)
for path in map(Path, sys.argv[1:]):
    for row in map(json.loads, (path / "results.jsonl").read_text().splitlines()):
        start = row["before"]["t"]
        stop = row["after"]["t"]
        # Round outwards to include the first and last partial interval.
        before = [(t, x) for t, x in stats if start - 1.5 <= t <= start]
        after = [(t, x) for t, x in stats if stop <= t <= stop + 1.5]
        if not (before and after):
            continue
        t0, a = before[-1]
        t1, b = after[0]
        writer.writerow(
            [
                path.name,
                row["pp"],
                row["slots"],
                row["rep"],
                round(stop - start, 3),
                round(t1 - t0, 3),
                round(100 * (b[7] - a[7]) / (sum(b) - sum(a)), 3),
            ]
        )
