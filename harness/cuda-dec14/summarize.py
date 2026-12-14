"""Summarize December CUDA trials without pooling unlike workloads."""

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

DATA = Path(__file__).resolve().parents[2] / "data" / "cuda-dec14"
GROUP = ["patch", "gpu", "test", "streams", "prompt", "generated"]
METRICS = ["burst_tok_s", "stream_tok_s", "decode_window_tok_s",
           "prefill_tok_s", "ttft_ms", "drain_ms"]


def load():
    groups = defaultdict(dict)
    with (DATA / "measurements.csv").open(newline="") as src:
        for row in csv.DictReader(src):
            key = tuple(row[k] for k in GROUP)
            index = row["arm"], int(row["launch"]), int(row["rep"])
            if index in groups[key]:
                raise ValueError(f"duplicate {key} {index}")
            groups[key][index] = row
    return groups


def summarize(groups, paired, by_launch):
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(GROUP + ["arm", "launch", "n"] + METRICS)
    for key, records in sorted(groups.items()):
        buckets = defaultdict(list)
        for (arm, launch, rep), row in records.items():
            if rep == 0:
                continue
            before = None
            if paired:
                if arm not in ("candidate", "on"):
                    continue
                control = "off" if arm == "on" else "prior"
                before = records.get((control, launch, rep))
                if before is None:
                    continue
                arm = f"{arm}/{control} %"
            buckets[arm, launch if by_launch else "all"].append((before, row))
        for (arm, launch), pairs in sorted(buckets.items()):
            summary = list(key) + [arm, launch, len(pairs)]
            for field in METRICS:
                values = []
                for control, row in pairs:
                    if not row[field]:
                        continue
                    value = float(row[field])
                    if control is not None:
                        if not control[field] or float(control[field]) == 0:
                            continue
                        value = 100 * (value / float(control[field]) - 1)
                    values.append(value)
                summary.append(f"{median(values):.2f}" if values else "")
            writer.writerow(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paired", action="store_true", help="median paired percent changes")
    parser.add_argument("--launches", action="store_true", help="report each launch separately")
    options = parser.parse_args()
    summarize(load(), options.paired, options.launches)
