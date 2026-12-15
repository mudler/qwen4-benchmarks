"""Summarize paired launches in bursts.csv. Repetition zero is a warmup."""

import csv
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median


def summary(directory):
    groups = defaultdict(list)
    with (directory / "bursts.csv").open() as file:
        for row in csv.DictReader(file):
            label = row["pair"] if row["pair"] in ("prof", "seeded") else "greedy"
            groups[label, int(row["slots"]), int(row["prompt"])].append(row)
    for (label, slots, prompt), rows in groups.items():
        timed = [row for row in rows if int(row["rep"])]
        print(label, slots, prompt, "matches including warmups",
              sum(int(r["matches"]) for r in rows), "/", slots * len(rows))
        if label == "prof":
            continue
        for key in ["prefill", "ttft_ms", "decode", "aggregate"]:
            base = [float(r[key + "_0"]) for r in timed]
            test = [float(r[key + "_1"]) for r in timed]
            delta = [100 * (y/x - 1) for x, y in zip(base, test)]
            wins = sum(d < 0 if key == "ttft_ms" else d > 0 for d in delta)
            print(f"  {key} {median(base):.2f} -> {median(test):.2f} "
                  f"{median(delta):+.2f}% [{min(delta):+.2f}, {max(delta):+.2f}] "
                  f"faster in {wins}/{len(delta)}")

    repeated = defaultdict(list)
    with (directory / "repeats.csv").open() as file:
        for row in csv.DictReader(file):
            repeated[int(row["slots"]), row["mode"]].append(int(row["matches"]))
    for (slots, mode), matches in repeated.items():
        print(f"Same mode {mode} at {slots} streams including warmups "
              f"{sum(matches)}/{slots * len(matches)} matched")


if __name__ == "__main__":
    summary(Path(sys.argv[1]))
