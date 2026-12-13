"""Summarize memory telemetry and process read counters for each burst."""

import csv
import json
import re
import sys
from pathlib import Path

w = csv.writer(sys.stdout, lineterminator="\n")
w.writerow(
    [
        "run",
        "prompt_tokens",
        "concurrency",
        "rep",
        "gpu_peak_mib",
        "rss_peak_mib",
        "anon_peak_mib",
        "file_peak_mib",
        "locked_peak_mib",
        "pin_peak_mib",
        "available_min_mib",
        "read_mib",
        "swap_peak_mib",
        "model_buffers",
    ]
)
for path in map(Path, sys.argv[1:]):
    samples = [
        json.loads(line) for line in (path / "mem.jsonl").read_text().splitlines()
    ]
    gpu = [
        float(line.split(",")[1])
        for line in (path / "gpu.csv").read_text().splitlines()[1:]
        if line.strip()
    ]
    buffers = re.findall(
        r"(\S+) model buffer size =\s+([0-9.]+) MiB",
        ((path / "server.log").read_text() if (path / "server.log").exists() else ""),
    )
    for line in (path / "results.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r["before"].get("pid") != r["after"].get("pid"):
            continue  # The API warmup spans two processes.
        s = [r["before"], r["after"]] + [
            x for x in samples if r["before"]["t"] < x["t"] < r["after"]["t"]
        ]
        w.writerow(
            [
                path.name,
                r["pp"],
                r["slots"],
                r["rep"],
                max(gpu),
                *[
                    round(max(x.get(k, 0) for x in s) / 1024, 2)
                    for k in ["VmRSS", "RssAnon", "RssFile", "VmLck", "VmPin"]
                ],
                round(min(x["MemAvailable"] for x in s) / 1024, 2),
                round(r["read"] / 2**20, 2),
                round(max(x.get("VmSwap", 0) for x in s) / 1024, 2),
                json.dumps(buffers),
            ]
        )
