"""Read MoE counters for the lifetime of each server, including warmup."""

import csv
import re
import sys
from pathlib import Path

FIELDS = [
    ("device_mib experts_mib", r"MoE cache size =\s+([\d.]+) MiB for ([\d.]+) MiB"),
    ("host_mib", r"MoE host cache size =\s+([\d.]+) MiB"),
    ("ubatch_max hits misses", r"ubatch <= (\d+): hits = (\d+), misses = (\d+)"),
    (
        "host_hits host_misses fallback",
        r"host hits = (\d+), host misses = (\d+), fallback experts = (\d+)",
    ),
    ("disk_reads disk_mib", r"disk: reads = (\d+), read = ([\d.]+) MiB"),
    (
        "large_uploads large_disk_gib large_read_seconds",
        r"(\d+) large-batch uploads, ([\d.]+) GiB read in \d+ pieces, ([\d.]+) s reading",
    ),
]
writer = csv.writer(sys.stdout, lineterminator="\n")
writer.writerow(
    ["run", "direct_io_files", *[k for keys, _ in FIELDS for k in keys.split()]]
)
for path in map(Path, sys.argv[1:]):
    log = (path / "server.log").read_text()
    row = [path.name, log.count("GiB model file with O_DIRECT")]
    for keys, pattern in FIELDS:
        match = re.search(pattern, log)
        if not match:
            raise ValueError(f"{path.name} missing {keys}")
        row.extend(match.groups())
    writer.writerow(row)
