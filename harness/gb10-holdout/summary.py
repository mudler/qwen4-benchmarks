"""Recompute paired burst rates, launch changes and token matches from the CSVs."""

import csv
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median


def groups(rows, *keys):
    result = defaultdict(list)
    for row in rows:
        result[tuple(row[k] for k in keys)].append(row)
    return result


def compare(rows, metric):
    def medians(keys):
        return [(median(float(r[metric + "_0"]) for r in group),
                 median(float(r[metric + "_1"]) for r in group))
                for group in groups(rows, *keys).values()]

    bursts = medians(["pair", "rep"])
    launches = medians(["pair"])
    base, test = map(median, zip(*bursts))
    changes = [100 * (y/x - 1) for x, y in bursts]
    wins = sum(d < 0 if metric == "ttft_ms" else d > 0 for d in changes)
    by_launch = [100 * (y/x - 1) for x, y in launches]
    print(f"  {metric:<10} {base:.2f} -> {test:.2f} {median(changes):+.2f}% "
          f"[{min(changes):+.2f}, {max(changes):+.2f}] faster in {wins}/{len(changes)}")
    if len(bursts) == len(rows) or metric == "aggregate":
        print("    Changes by launch", ", ".join(f"{d:+.2f}%" for d in by_launch))


def summary(directory):
    with (directory / "requests.csv").open() as file:
        data = groups(csv.DictReader(file), "kind", "slots", "prompt")
    for key, rows in data.items():
        count = sum(int(r["same_text"]) for r in rows)
        print(*key, "matching text including warmups", f"{count}/{len(rows)}")
        for mode in ("0", "1"):
            repeated = [int(r["repeat_" + mode]) for r in rows if r["repeat_" + mode]]
            if repeated:
                print(f"  a vs b in mode {mode} {sum(repeated)}/{len(repeated)}")
        warm = [r for r in rows if int(r["rep"])]
        cold = [r for r in rows if not int(r["rep"])]
        for label, selection in [("warmup", cold), ("timed", warm)]:
            largest = max(int(r["read_bytes_" + m]) for r in selection for m in "01")
            if largest:
                print(f"  {label} maximum server read bytes {largest}")
        if key[0] not in ("prof", "fresh"):
            for metric in ("prefill", "ttft_ms", "decode", "aggregate"):
                compare(warm, metric)

    with (directory / "ordered.csv").open() as file:
        cases = groups(csv.DictReader(file), "kind", "slots", "temp", "same_slot")
    for key, rows in cases.items():
        count = sum(int(r["same_text"]) for r in rows)
        matching = sum(int(r["same_ids"]) for r in rows)
        print("ordered run, slots, temperature, same slot", *key,
              f"text {count}/{len(rows)} IDs {matching}/{128 * len(rows)}")


if __name__ == "__main__":
    summary(Path(sys.argv[1]))
